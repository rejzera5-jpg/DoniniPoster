package pl.donini.accounts;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Bitmap;
import android.graphics.Color;
import android.graphics.Typeface;
import android.net.Uri;
import android.os.Bundle;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.webkit.CookieManager;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONObject;

/** Браузер одного аккаунта. Свой процес и своя папка данных = свои куки, вход сохраняется. */
public class WebActivity extends Activity {
    WebView web;
    ProgressBar bar;
    ValueCallback<Uri[]> fileCb;
    Files files;
    String login, pass, home, url;
    int autoLeft = 3; // сколько раз подряд подставлять пароль (чтобы не зациклиться при неверном пароле)
    // вход через почту: сайт присылает код/ссылку в письме, приложение само его находит
    boolean mailLogin;
    String boxLogin, boxPass, boxRcpt, match, siteName;
    volatile long baseUid = -1;
    volatile boolean waiting;
    volatile String lastCode = "";
    TextView banner;

    int dp(float v) { return (int) (v * getResources().getDisplayMetrics().density + 0.5f); }

    @Override
    protected void onCreate(Bundle b) {
        Intent i = getIntent();
        String id = i.getStringExtra("id");
        try {
            WebView.setDataDirectorySuffix(Store.suffix(id));
        } catch (Exception ignored) { }
        super.onCreate(b);
        login = i.getStringExtra("login");
        pass = i.getStringExtra("pass");
        home = i.getStringExtra("home");
        url = i.getStringExtra("url");
        mailLogin = i.getBooleanExtra("mail_login", false);
        boxLogin = i.getStringExtra("box_login");
        boxPass = i.getStringExtra("box_pass");
        boxRcpt = i.getStringExtra("box_rcpt");
        match = i.getStringExtra("match");
        siteName = i.getStringExtra("site_name");
        int color = MainActivity.parse(i.getStringExtra("color"), 0xff23e5db);
        int ink = MainActivity.parse(i.getStringExtra("ink"), Color.BLACK);
        getWindow().setStatusBarColor(color);

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);

        LinearLayout top = new LinearLayout(this);
        top.setBackgroundColor(color);
        top.setGravity(Gravity.CENTER_VERTICAL);
        top.setPadding(dp(4), 0, dp(4), 0);
        top.addView(tb("✕", ink, v -> finish()));
        TextView t = new TextView(this);
        t.setText(i.getStringExtra("name"));
        t.setTextColor(ink);
        t.setTextSize(16);
        t.setTypeface(Typeface.DEFAULT_BOLD);
        t.setSingleLine(true);
        t.setPadding(dp(4), 0, dp(4), 0);
        top.addView(t, new LinearLayout.LayoutParams(0, -2, 1));
        top.addView(tb("‹", ink, v -> { if (web.canGoBack()) web.goBack(); }));
        top.addView(tb("⟳", ink, v -> web.reload()));
        top.addView(tb("✉", ink, v -> web.loadUrl(url)));
        top.addView(tb("⌂", ink, v -> web.loadUrl(origin(home))));
        root.addView(top, new LinearLayout.LayoutParams(-1, dp(48)));

        bar = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        bar.setMax(100);
        root.addView(bar, new LinearLayout.LayoutParams(-1, dp(3)));

        banner = new TextView(this);
        banner.setBackgroundColor(0xff2b2731);
        banner.setTextColor(0xffefe9e2);
        banner.setTextSize(14);
        banner.setPadding(dp(12), dp(8), dp(12), dp(8));
        banner.setVisibility(View.GONE);
        banner.setOnClickListener(v -> {
            if (!lastCode.isEmpty()) {
                ((android.content.ClipboardManager) getSystemService(CLIPBOARD_SERVICE)).setPrimaryClip(android.content.ClipData.newPlainText("code", lastCode));
                Toast.makeText(this, "Код скопирован", Toast.LENGTH_SHORT).show();
            } else if (!waiting) startWaiting();
        });
        root.addView(banner, new LinearLayout.LayoutParams(-1, -2));

        web = new WebView(this);
        root.addView(web, new LinearLayout.LayoutParams(-1, 0, 1));
        setContentView(root);

        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setDatabaseEnabled(true);
        s.setLoadWithOverviewMode(true);
        s.setUseWideViewPort(true);
        s.setSupportZoom(true);
        s.setBuiltInZoomControls(true);
        s.setDisplayZoomControls(false);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_COMPATIBILITY_MODE);
        // как обычный Chrome на телефоне, а не «встроенный браузер»
        s.setUserAgentString(s.getUserAgentString().replace("; wv", "").replaceAll("Version/[\\d.]+ ", ""));
        CookieManager cm = CookieManager.getInstance();
        cm.setAcceptCookie(true);
        cm.setAcceptThirdPartyCookies(web, true);

        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                Uri u = r.getUrl();
                String sc = u.getScheme() == null ? "" : u.getScheme();
                if (sc.equals("http") || sc.equals("https")) return false;
                if (sc.equals("blob") || sc.equals("data")) { files.fromPage(u.toString(), "", ""); return true; }
                try {
                    Intent x = sc.equals("intent") ? Intent.parseUri(u.toString(), Intent.URI_INTENT_SCHEME) : new Intent(Intent.ACTION_VIEW, u);
                    x.addCategory(Intent.CATEGORY_BROWSABLE);
                    x.setComponent(null);
                    x.setSelector(null);
                    startActivity(x);
                } catch (Exception e) {
                    Toast.makeText(WebActivity.this, "Не открылось: " + sc, Toast.LENGTH_SHORT).show();
                }
                return true;
            }

            @Override
            public void onPageStarted(WebView v, String u, Bitmap f) { bar.setVisibility(View.VISIBLE); }

            @Override
            public void onPageFinished(WebView v, String u) {
                bar.setVisibility(View.INVISIBLE);
                CookieManager.getInstance().flush();
                v.evaluateJavascript(Files.HOOK, null);
                autofill();
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public void onProgressChanged(WebView v, int p) { bar.setProgress(p); }

            @Override
            public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> cb, FileChooserParams p) {
                if (fileCb != null) fileCb.onReceiveValue(null);
                fileCb = cb;
                try {
                    Intent x = p.createIntent();
                    if (p.getMode() == FileChooserParams.MODE_OPEN_MULTIPLE) x.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
                    startActivityForResult(x, 7);
                } catch (Exception e) {
                    fileCb = null;
                    return false;
                }
                return true;
            }
        });

        // скачивание файлов (этикетка посылки и т.п.): без этого кнопка «Pobierz etykietę» ничего не делает
        files = new Files(this, web);
        web.addJavascriptInterface(files, "DNF");
        web.setDownloadListener((dUrl, ua, cd, mime, len) -> files.fromUrl(dUrl, ua, cd, mime));

        if (mailLogin) {
            web.addJavascriptInterface(new Object() {
                @android.webkit.JavascriptInterface
                public void step(String s) { runOnUiThread(() -> startWaiting()); }
            }, "DN");
            // запоминаем, какие письма уже были, — код ищем только в новых
            if (boxLogin != null && !boxLogin.isEmpty()) new Thread(() -> {
                try { baseUid = Mail.uidNext(boxLogin, boxPass); } catch (Exception e) { baseUid = 0; }
            }).start();
        }

        if (b != null) web.restoreState(b);
        else web.loadUrl(url);
    }

    void say(String s) {
        banner.setText(s);
        banner.setVisibility(s == null || s.isEmpty() ? View.GONE : View.VISIBLE);
    }

    /** Почта вписана / на странице поле для кода → ждём письмо сайта и подставляем код (или открываем ссылку). */
    void startWaiting() {
        if (waiting || !mailLogin) return;
        String sn = siteName == null || siteName.isEmpty() ? "сайта" : siteName;
        if (boxLogin == null || boxLogin.isEmpty()) {
            say("✉ " + sn + " пришлёт код на " + login + " — откройте письмо и впишите код. Чтобы код вписывался сам, добавьте аккаунту пароль почты.");
            return;
        }
        waiting = true;
        lastCode = "";
        say("✉ Ждём письмо от " + sn + " на " + (boxRcpt != null && !boxRcpt.isEmpty() ? login : boxLogin) + "…");
        new Thread(() -> {
            long until = System.currentTimeMillis() + 5 * 60_000L;
            int n = 0;
            while (waiting && System.currentTimeMillis() < until && !isFinishing()) {
                try { Thread.sleep(n == 0 ? 4000 : 6000); } catch (InterruptedException e) { break; }
                n++;
                try {
                    long from = baseUid < 0 ? Mail.uidNext(boxLogin, boxPass) - 3 : baseUid;
                    Mail.LoginMail r = Mail.findLogin(boxLogin, boxPass, boxRcpt, match == null ? "" : match, from);
                    if (r == null) continue;
                    baseUid = r.uid + 1;  // следующий код (если попросите ещё раз) — из следующих писем
                    waiting = false;
                    runOnUiThread(() -> {
                        if (!r.code.isEmpty()) {
                            lastCode = r.code;
                            fillCode(r.code);
                            say("✓ Код " + r.code + " из письма вписан. Не подошёл? Нажмите сюда — скопировать.");
                        } else {
                            say("✓ Открываю ссылку для входа из письма…");
                            web.loadUrl(r.link);
                        }
                    });
                    return;
                } catch (Exception e) {
                    final String err = Mail.explain(boxLogin, e);
                    runOnUiThread(() -> say("⚠ Почта: " + err));
                }
            }
            if (waiting) {
                waiting = false;
                runOnUiThread(() -> say("Письмо с кодом не пришло за 5 минут. Нажмите сюда, чтобы ждать ещё."));
            }
        }).start();
    }

    static final String JS_COMMON = "function vis(e){var r=e.getBoundingClientRect();return r.width>0&&r.height>0&&getComputedStyle(e).visibility!='hidden';}"
            + "function setv(e,v){if(!v||e.value===v)return false;var d=Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value');d.set.call(e,v);"
            + "['input','change','keyup','blur'].forEach(function(t){e.dispatchEvent(new Event(t,{bubbles:true}));});return true;}"
            + "function attrs(e){return (e.name||'')+' '+(e.id||'')+' '+(e.autocomplete||'')+' '+(e.placeholder||'')+' '+(e.getAttribute('aria-label')||'')+' '+(e.getAttribute('data-testid')||'');}"
            + "function isCode(e){if(e.type=='email'||e.type=='password'||e.type=='hidden')return false;var a=attrs(e);"
            + "return e.autocomplete=='one-time-code'||/(code|otp|pin|verif|c[oó]digo|token)/i.test(a)||(e.maxLength==1&&/^(text|tel|number)$/.test(e.type));}"
            + "function ins(){var r=[];(function walk(d){[].slice.call(d.querySelectorAll('input')).forEach(function(e){r.push(e);});"
            + "[].slice.call(d.querySelectorAll('*')).forEach(function(x){if(x.shadowRoot)walk(x.shadowRoot);});})(document);return r.filter(vis);}"
            + "function btns(){var r=[];(function walk(d){[].slice.call(d.querySelectorAll('button,[role=button],input[type=submit],a')).forEach(function(e){r.push(e);});"
            + "[].slice.call(d.querySelectorAll('*')).forEach(function(x){if(x.shadowRoot)walk(x.shadowRoot);});})(document);return r.filter(vis);}"
            + "function press(rx){var b=btns().filter(function(x){return rx.test((x.textContent||x.value||'').trim());})[0];if(b&&!b.disabled){b.click();return true;}return false;}";

    /** Вход через почту: вписать почту и нажать «Продолжить»; увидели поле для кода — сказать приложению. */
    void mailAutofill() {
        String js = "(function(L){if(window.__dnm)return;window.__dnm=1;" + JS_COMMON
                + "var n=0,filled=0,told=0,clicked=0;"
                + "var LOGIN=/login|signin|sign-in|auth|acceso|iniciar|inicia|entrar|registr|account|cuenta/i;"
                + "var NEXT=/^(continuar|continue|siguiente|next|enviar|send|acceder|entrar|iniciar sesi[oó]n|inicia sesi[oó]n|log ?in|sign ?in|dalej|weiter|войти|далее|recibir c[oó]digo|enviar c[oó]digo)/i;"
                + "function go(){if(++n>900){clearInterval(t);return;}var a=ins();"
                + "var codes=a.filter(isCode);if(codes.length){if(!told){told=1;try{DN.step('code');}catch(e){}}return;}"
                + "var em=a.filter(function(e){return e.type=='email'||(/^(text|tel)$/.test(e.type)&&/(mail|correo|login|user|ident)/i.test(attrs(e)));})[0];"
                // только окно входа (не подписка на рассылку внизу страницы)
                + "if(em&&!(LOGIN.test(location.href)||em.closest('[role=dialog],dialog,[class*=login],[class*=Login],[class*=auth],[class*=Auth],[class*=signin],[class*=SignIn],[class*=modal],[class*=Modal]')))em=null;"
                + "if(em){if(!em.value&&filled<2){setv(em,L);filled++;setTimeout(function(){var f=em.form;var b=f&&f.querySelector('button[type=submit],input[type=submit]');"
                + "if(b&&!b.disabled)b.click();else press(NEXT);try{DN.step('email');}catch(e){}},900);}"
                + "else if(em.value&&em.value.toLowerCase()==L.toLowerCase()&&!told){told=1;try{DN.step('email');}catch(e){}}return;}"
                + "if(clicked<1&&(LOGIN.test(location.href)||document.querySelector('[role=dialog],dialog[open]'))){"
                + "if(press(/(e-?mail|correo)/i))clicked++;}}"
                + "var t=setInterval(go,700);go();})(" + JSONObject.quote(login == null ? "" : login) + ")";
        web.evaluateJavascript(js, null);
    }

    /** Вписать код из письма (одно поле или по цифре в каждое) и нажать «Подтвердить». */
    void fillCode(String code) {
        String js = "(function(C){" + JS_COMMON
                + "var c=ins().filter(isCode);if(!c.length){var f=document.activeElement;if(f&&f.tagName=='INPUT')c=[f];}if(!c.length)return 'nofield';"
                + "if(c.length>=C.length&&c.every(function(e){return e.maxLength==1;})){for(var i=0;i<C.length;i++){c[i].focus();setv(c[i],C[i]);}}"
                + "else{c[0].focus();setv(c[0],C);}"
                + "setTimeout(function(){var f=c[0].form;var b=f&&f.querySelector('button[type=submit],input[type=submit]');"
                + "if(b&&!b.disabled)b.click();else press(/^(verificar|verify|confirmar|confirm|continuar|continue|enviar|send|acceder|entrar|aceptar|siguiente|next|iniciar|войти|подтвердить)/i);},700);return 'ok';})("
                + JSONObject.quote(code) + ")";
        web.evaluateJavascript(js, r -> {
            if (r != null && r.contains("nofield")) say("Код из письма: " + code + " (поле для кода не нашёл — нажмите сюда, чтобы скопировать, и вставьте сами)");
        });
    }

    static String origin(String u) {
        try {
            Uri x = Uri.parse(u);
            return x.getScheme() + "://" + x.getHost() + "/";
        } catch (Exception e) {
            return u;
        }
    }

    TextView tb(String s, int ink, View.OnClickListener l) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setTextColor(ink);
        t.setTextSize(20);
        t.setGravity(Gravity.CENTER);
        t.setOnClickListener(l);
        t.setLayoutParams(new LinearLayout.LayoutParams(dp(44), ViewGroup.LayoutParams.MATCH_PARENT));
        return t;
    }

    /** На странице входа сам вписывает почту и пароль и нажимает «Войти». */
    void autofill() {
        if (mailLogin) { mailAutofill(); return; }
        if (autoLeft <= 0 || pass == null || pass.isEmpty()) return;
        String js = "(function(L,P){if(window.__dn)return;window.__dn=1;var n=0,sent=0;"
                + "var LOGIN=/login|signin|sign-in|logowan|zaloguj|auth|anmeld|connexion|account\\/|konto|prihlas|bejelentkez|prijav/i;"
                + "function vis(e){var r=e.getBoundingClientRect();return r.width>0&&r.height>0&&getComputedStyle(e).visibility!='hidden';}"
                + "function setv(e,v){if(!v||e.value===v)return false;var d=Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value');d.set.call(e,v);"
                + "['input','change','blur'].forEach(function(t){e.dispatchEvent(new Event(t,{bubbles:true}));});return true;}"
                + "function go(){if(++n>80){clearInterval(t);return;}"
                + "var ins=[].slice.call(document.querySelectorAll('input')).filter(vis);"
                + "var pw=ins.filter(function(e){return e.type=='password';})[0];"
                + "if(!pw&&!LOGIN.test(location.href))return;"
                + "var us=ins.filter(function(e){return /^(email|text|tel)$/.test(e.type)&&/(mail|user|login|phone|tel|ident)/i.test((e.name||'')+' '+(e.id||'')+' '+(e.autocomplete||'')+' '+e.type);})[0];"
                + "var ch=false;if(us)ch=setv(us,L)||ch;if(pw)ch=setv(pw,P)||ch;"
                + "if(ch&&sent<2){sent++;window.DN_FILLED=1;setTimeout(function(){var f=(pw||us).form;"
                + "var b=f&&f.querySelector('button[type=submit],input[type=submit]');"
                + "if(!b)b=[].slice.call(document.querySelectorAll('button')).filter(vis).filter(function(x){return /zaloguj|log ?in|sign ?in|dalej|continue|next|войти|далее|weiter|anmelden|entrar|iniciar|prihl|bejelentkez|prijav|intr/i.test(x.textContent);})[0];"
                + "if(b&&!b.disabled)b.click();},800);}}"
                + "var t=setInterval(go,500);go();})(" + JSONObject.quote(login == null ? "" : login) + "," + JSONObject.quote(pass) + ")";
        web.evaluateJavascript(js, null);
        String u = web.getUrl() == null ? "" : web.getUrl().toLowerCase();
        if (u.contains("login") || u.contains("logowan") || u.contains("signin")) autoLeft--;
    }

    /** Выбранные фото. Галерея Android часто отдаёт их списком (ClipData), даже одно фото, —
     *  стандартный parseResult читает только getData() и тогда возвращает пусто: сайт видит «ошибку». */
    static Uri[] pickedFiles(int res, Intent data) {
        if (res != RESULT_OK || data == null) return null;
        java.util.ArrayList<Uri> out = new java.util.ArrayList<>();
        android.content.ClipData clip = data.getClipData();
        if (clip != null) {
            for (int k = 0; k < clip.getItemCount(); k++) {
                Uri u = clip.getItemAt(k).getUri();
                if (u != null && !out.contains(u)) out.add(u);
            }
        }
        if (data.getData() != null && !out.contains(data.getData())) out.add(data.getData());
        if (out.isEmpty()) return WebChromeClient.FileChooserParams.parseResult(res, data);
        return out.toArray(new Uri[0]);
    }

    @Override
    protected void onActivityResult(int req, int res, Intent data) {
        if (req == 7 && fileCb != null) {
            fileCb.onReceiveValue(pickedFiles(res, data));
            fileCb = null;
            return;
        }
        super.onActivityResult(req, res, data);
    }

    @Override
    public void onBackPressed() {
        if (web != null && web.canGoBack()) web.goBack();
        else super.onBackPressed();
    }

    @Override
    protected void onSaveInstanceState(Bundle o) {
        super.onSaveInstanceState(o);
        if (web != null) web.saveState(o);
    }

    @Override
    protected void onPause() {
        super.onPause();
        CookieManager.getInstance().flush();
    }
}
