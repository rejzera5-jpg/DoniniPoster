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
    String login, pass, home, url;
    int autoLeft = 3; // сколько раз подряд подставлять пароль (чтобы не зациклиться при неверном пароле)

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

        if (b != null) web.restoreState(b);
        else web.loadUrl(url);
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

    @Override
    protected void onActivityResult(int req, int res, Intent data) {
        if (req == 7 && fileCb != null) {
            fileCb.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(res, data));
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
