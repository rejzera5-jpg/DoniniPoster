package pl.donini.accounts;

import android.app.Activity;
import android.app.ActivityManager;
import android.app.AlertDialog;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.text.Editable;
import android.text.InputType;
import android.text.TextWatcher;
import android.text.format.DateUtils;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.WindowManager;
import android.widget.ArrayAdapter;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.Spinner;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;
import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Date;
import java.util.List;
import java.util.Locale;

/** Отдельное приложение: только аккаунты. Всё хранится на телефоне, компьютер не нужен. */
public class MainActivity extends Activity {
    static final int BG = 0xff121014, CARD = 0xff1e1b22, INK = 0xffefe9e2, MUTED = 0xff9a929f, ACCENT = 0xff23e5db, OK = 0xff58c98a;
    static final int REQ_SAVE = 21, REQ_LOAD = 22;

    Store store;
    SharedPreferences sp;
    LinearLayout list;
    EditText search;
    TextView status;
    byte[] pendingBackup;
    final Handler ui = new Handler(Looper.getMainLooper());

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        getWindow().setStatusBarColor(BG);
        getWindow().setNavigationBarColor(BG);
        getWindow().setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_STATE_HIDDEN);
        store = Store.get(this);
        sp = getSharedPreferences("pc", MODE_PRIVATE);
        Mail.onChange = () -> ui.post(this::render);
        build();
        render();
        handle(getIntent());
        MailJob.schedule(this);
        if (Mail.enabled(store)) askNotifyPermission();
    }

    @Override
    protected void onNewIntent(Intent i) {
        super.onNewIntent(i);
        handle(i);
    }

    @Override
    protected void onResume() {
        super.onResume();
        render();
        ui.removeCallbacks(tick);
        ui.postDelayed(tick, System.currentTimeMillis() - store.mail().optLong("last_check") > 2 * 60_000L ? 800 : 3 * 60_000L);
        if (waitingUpdate != null && Updater.canInstall(this)) {
            JSONObject u = waitingUpdate;
            waitingUpdate = null;
            doInstall(u);
        } else if (System.currentTimeMillis() - getSharedPreferences("upd", MODE_PRIVATE).getLong("checked", 0) > 60_000L) {
            checkUpdate(false);
        }
    }

    // ---------- обновления ----------
    JSONObject waitingUpdate;
    boolean checking;

    void checkUpdate(boolean loud) {
        if (checking) return;
        checking = true;
        if (loud) Toast.makeText(this, "Проверяю обновления…", Toast.LENGTH_SHORT).show();
        new Thread(() -> {
            JSONObject u = Updater.check(this);
            ui.post(() -> {
                checking = false;
                if (isFinishing()) return;
                if (u == null) {
                    if (loud) toast("У вас последняя версия (" + Updater.currentName(this) + ")");
                    return;
                }
                String notes = u.optString("notes");
                dialog().setTitle("Новая версия " + u.optString("versionName"))
                        .setMessage((notes.isEmpty() ? "" : notes + "\n\n") + "Аккаунты и входы сохранятся.")
                        .setPositiveButton("Обновить", (d, w) -> doInstall(u))
                        .setNegativeButton("Позже", null).show();
            });
        }).start();
    }

    void doInstall(JSONObject u) {
        if (!Updater.canInstall(this)) {
            waitingUpdate = u;
            dialog().setTitle("Разрешите обновления")
                    .setMessage("Android попросит один раз разрешить этому приложению устанавливать обновления. Включите переключатель и вернитесь назад — обновление продолжится само.")
                    .setPositiveButton("Открыть настройки", (d, w) -> Updater.askPermission(this))
                    .setNegativeButton("Отмена", (d, w) -> waitingUpdate = null).show();
            return;
        }
        Toast.makeText(this, "Скачиваю обновление…", Toast.LENGTH_SHORT).show();
        new Thread(() -> {
            String err = Updater.install(this, u);
            if (err != null) ui.post(() -> toast(err));
        }).start();
    }

    int dp(float v) { return (int) TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v, getResources().getDisplayMetrics()); }

    TextView text(String s, float size, int color, boolean bold) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setTextSize(size);
        t.setTextColor(color);
        if (bold) t.setTypeface(Typeface.DEFAULT_BOLD);
        return t;
    }

    GradientDrawable round(int color, float r) {
        GradientDrawable g = new GradientDrawable();
        g.setColor(color);
        g.setCornerRadius(dp(r));
        return g;
    }

    TextView button(String s, int bg, int fg, View.OnClickListener l) {
        TextView t = text(s, 16, fg, true);
        t.setGravity(Gravity.CENTER);
        t.setPadding(dp(14), dp(9), dp(14), dp(9));
        t.setBackground(round(bg, 10));
        t.setOnClickListener(l);
        return t;
    }

    AlertDialog.Builder dialog() { return new AlertDialog.Builder(this, AlertDialog.THEME_DEVICE_DEFAULT_DARK); }

    void toast(String s) { Toast.makeText(this, s, Toast.LENGTH_LONG).show(); }

    // ---------- экраны: панель сайтов → аккаунты сайта; сообщения ----------
    String curSite = null;   // открытый сайт (null — панель)
    boolean inbox = false;   // экран «Сообщения»
    LinearLayout headBox;
    ScrollView scroll;

    void build() {
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(BG);
        root.setPadding(dp(14), dp(12), dp(14), 0);

        headBox = new LinearLayout(this);
        headBox.setGravity(Gravity.CENTER_VERTICAL);
        root.addView(headBox, new LinearLayout.LayoutParams(-1, dp(52)));

        status = text("", 12, MUTED, false);
        status.setPadding(dp(2), dp(2), 0, dp(8));
        root.addView(status);

        search = new EditText(this);
        search.setHint("🔍  Поиск по всем аккаунтам");
        search.setHintTextColor(MUTED);
        search.setTextColor(INK);
        search.setSingleLine(true);
        search.setBackground(round(CARD, 12));
        search.setPadding(dp(14), dp(10), dp(14), dp(10));
        search.addTextChangedListener(new TextWatcher() {
            public void beforeTextChanged(CharSequence s, int a, int b, int c) { }
            public void onTextChanged(CharSequence s, int a, int b, int c) { render(); }
            public void afterTextChanged(Editable e) { }
        });
        root.addView(search, new LinearLayout.LayoutParams(-1, -2));

        scroll = new ScrollView(this);
        list = new LinearLayout(this);
        list.setOrientation(LinearLayout.VERTICAL);
        list.setPadding(0, dp(6), 0, dp(40));
        scroll.addView(list);
        root.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1));
        setContentView(root);
    }

    TextView iconBtn(String s, View.OnClickListener l) {
        TextView t = text(s, 20, INK, true);
        t.setGravity(Gravity.CENTER);
        t.setBackground(round(0xff2b2731, 12));
        t.setOnClickListener(l);
        t.setLayoutParams(lpWH(dp(44), dp(44), dp(8)));
        return t;
    }

    static LinearLayout.LayoutParams lpWH(int w, int h, int left) {
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(w, h);
        lp.leftMargin = left;
        return lp;
    }

    /** Значок сайта: настоящий (с сайта) или цветной квадрат с буквами. */
    View siteIcon(JSONObject site, int size) {
        android.graphics.Bitmap bm = Icons.get(this, site, () -> ui.post(this::render));
        if (bm != null) {
            android.widget.ImageView iv = new android.widget.ImageView(this);
            iv.setImageBitmap(bm);
            iv.setScaleType(android.widget.ImageView.ScaleType.FIT_CENTER);
            iv.setPadding(dp(size / 9f), dp(size / 9f), dp(size / 9f), dp(size / 9f));
            iv.setBackground(round(0xffffffff, size / 4f));
            iv.setClipToOutline(true);
            return iv;
        }
        String letter = site.optString("letter", "?");
        TextView b = text(letter, letter.length() > 2 ? size / 4.2f : size / 2.8f, parse(site.optString("ink"), Color.BLACK), true);
        b.setGravity(Gravity.CENTER);
        b.setBackground(round(parse(site.optString("color"), ACCENT), size / 4f));
        return b;
    }

    TextView badge(int n) {
        TextView t = text(n > 99 ? "99+" : String.valueOf(n), 11, 0xffffffff, true);
        t.setGravity(Gravity.CENTER);
        t.setMinWidth(dp(20));
        t.setPadding(dp(5), dp(1), dp(5), dp(1));
        t.setBackground(round(0xffe5484d, 10));
        return t;
    }

    void header() {
        headBox.removeAllViews();
        int unread = store.unread();
        if (inbox || curSite != null) {
            headBox.addView(iconBtn("‹", v -> back()), lpWH(dp(44), dp(44), 0));
            if (curSite != null && !inbox) {
                JSONObject site = store.site(curSite);
                View ic = siteIcon(site, 36);
                headBox.addView(ic, lpWH(dp(36), dp(36), dp(10)));
                TextView t = text(site.optString("name"), 21, INK, true);
                t.setSingleLine(true);
                t.setPadding(dp(10), 0, 0, 0);
                headBox.addView(t, new LinearLayout.LayoutParams(0, -2, 1));
                headBox.addView(iconBtn("＋", v -> edit(null)));
                headBox.addView(iconBtn("⋮", v -> siteMenu(curSite)));
            } else {
                TextView t = text("Сообщения", 21, INK, true);
                t.setPadding(dp(12), 0, 0, 0);
                headBox.addView(t, new LinearLayout.LayoutParams(0, -2, 1));
                if (unread > 0) headBox.addView(iconBtn("✓", v -> { store.markRead(null); render(); }));
                headBox.addView(iconBtn("⟳", v -> checkMail(true)));
            }
            return;
        }
        headBox.addView(text("Аккаунты", 24, INK, true), new LinearLayout.LayoutParams(0, -2, 1));
        android.widget.FrameLayout mail = new android.widget.FrameLayout(this);
        mail.addView(iconBtn("✉", v -> { inbox = true; render(); }), new android.widget.FrameLayout.LayoutParams(dp(44), dp(44), Gravity.BOTTOM | Gravity.START));
        if (unread > 0) mail.addView(badge(unread), new android.widget.FrameLayout.LayoutParams(-2, -2, Gravity.TOP | Gravity.END));
        headBox.addView(mail, lpWH(dp(54), dp(52), dp(4)));
        TextView add = iconBtn("＋", v -> edit(null));
        add.setBackground(round(ACCENT, 12));
        add.setTextColor(0xff002f34);
        headBox.addView(add);
        headBox.addView(iconBtn("⋮", v -> mainMenu()));
    }

    void back() {
        if (inbox) inbox = false;
        else curSite = null;
        search.setText("");
        render();
        scroll.scrollTo(0, 0);
    }

    @Override
    public void onBackPressed() {
        if (inbox || curSite != null) back();
        else super.onBackPressed();
    }

    void render() {
        if (list == null) return;
        header();
        list.removeAllViews();
        JSONArray acc = store.accounts();
        String q = search.getText().toString().trim().toLowerCase();
        search.setVisibility(inbox || acc.length() < 4 ? View.GONE : View.VISIBLE);
        if (inbox) { renderInbox(); return; }

        if (!q.isEmpty()) {  // поиск — по всем сайтам
            int shown = 0;
            for (int i = 0; i < acc.length(); i++) {
                JSONObject a = acc.optJSONObject(i);
                String hay = (a.optString("name") + " " + a.optString("login") + " " + a.optString("phone") + " " + a.optString("note") + " " + store.site(a.optString("site")).optString("name")).toLowerCase();
                if (hay.contains(q)) { list.addView(row(a, store.site(a.optString("site")))); shown++; }
            }
            status.setText("Найдено: " + shown);
            return;
        }

        if (curSite != null) {
            JSONObject site = store.site(curSite);
            int n = 0;
            for (int i = 0; i < acc.length(); i++) {
                JSONObject a = acc.optJSONObject(i);
                if (curSite.equals(a.optString("site"))) { list.addView(row(a, site)); n++; }
            }
            status.setText(n == 0 ? "" : "Аккаунтов: " + n + " · «Перейти» — сразу в аккаунт · долгое нажатие — меню");
            if (n == 0) {
                TextView e = text("На " + site.optString("name") + " аккаунтов пока нет.", 15, MUTED, false);
                e.setPadding(dp(4), dp(24), 0, dp(14));
                list.addView(e);
                list.addView(button("＋ Добавить аккаунт", ACCENT, 0xff002f34, v -> edit(null)));
                TextView b2 = button("Вставить списком", 0xff2b2731, INK, v -> bulkDialog());
                list.addView(b2, lpTop(dp(8)));
            }
            return;
        }

        // ---- панель: значки сайтов ----
        List<JSONObject> used = new ArrayList<>(), other = new ArrayList<>();
        for (JSONObject s : store.boardSites()) (store.count(s.optString("id")) > 0 ? used : other).add(s);
        status.setText(acc.length() == 0 ? "Выберите сайт и добавьте аккаунты" : "Аккаунтов: " + acc.length() + (Mail.enabled(store) ? " · 🔔 уведомления включены" : " · 🔕 уведомления выключены (⋮)"));
        if (acc.length() == 0) {
            TextView e = text("Нажмите на значок сайта (например Wallapop или OLX) и добавьте аккаунт: почта и пароль. Первый раз приложение само впишет пароль, дальше — кнопка «Перейти».", 14, MUTED, false);
            e.setPadding(dp(2), dp(8), 0, dp(4));
            e.setLineSpacing(0, 1.2f);
            list.addView(e);
        }
        grid(used, true);
        if (!other.isEmpty()) {
            TextView h = text(used.isEmpty() ? "САЙТЫ" : "ДОБАВИТЬ НА ДРУГОЙ САЙТ", 12, MUTED, true);
            h.setPadding(dp(4), dp(22), 0, dp(4));
            list.addView(h);
            grid(other, false);
        }
    }

    static LinearLayout.LayoutParams lpTop(int top) {
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, -2);
        lp.topMargin = top;
        return lp;
    }

    void grid(List<JSONObject> sites, boolean big) {
        int cols = big ? 3 : 4;
        LinearLayout row = null;
        for (int i = 0; i < sites.size(); i++) {
            if (i % cols == 0) {
                row = new LinearLayout(this);
                list.addView(row, lpTop(dp(10)));
            }
            row.addView(tile(sites.get(i), big), tileLp(i % cols));
        }
        if (row != null) for (int k = sites.size() % cols; k != 0 && k < cols; k++) row.addView(new View(this), tileLp(k));
    }

    LinearLayout.LayoutParams tileLp(int col) {
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, -2, 1);
        lp.leftMargin = col == 0 ? 0 : dp(10);
        return lp;
    }

    View tile(JSONObject site, boolean big) {
        final String id = site.optString("id");
        LinearLayout t = new LinearLayout(this);
        t.setOrientation(LinearLayout.VERTICAL);
        t.setGravity(Gravity.CENTER_HORIZONTAL);
        t.setPadding(dp(6), dp(big ? 14 : 10), dp(6), dp(big ? 12 : 8));
        t.setBackground(round(big ? CARD : 0xff19171c, 18));
        int size = big ? 58 : 40;
        android.widget.FrameLayout f = new android.widget.FrameLayout(this);
        f.addView(siteIcon(site, size), new android.widget.FrameLayout.LayoutParams(dp(size), dp(size), Gravity.CENTER));
        int un = store.unreadSite(id);
        if (un > 0) f.addView(badge(un), new android.widget.FrameLayout.LayoutParams(-2, -2, Gravity.TOP | Gravity.END));
        t.addView(f, new LinearLayout.LayoutParams(dp(size + 14), dp(size + 6)));
        TextView n = text(site.optString("name"), big ? 14 : 12, big ? INK : MUTED, big);
        n.setSingleLine(true);
        n.setEllipsize(android.text.TextUtils.TruncateAt.END);
        n.setGravity(Gravity.CENTER);
        n.setPadding(0, dp(6), 0, 0);
        t.addView(n, new LinearLayout.LayoutParams(-1, -2));
        if (big) {
            int c = store.count(id);
            t.addView(text(c + " " + plural(c, "аккаунт", "аккаунта", "аккаунтов"), 12, MUTED, false));
        }
        t.setOnClickListener(v -> { curSite = id; render(); scroll.scrollTo(0, 0); });
        t.setOnLongClickListener(v -> { siteMenu(id); return true; });
        return t;
    }

    static String plural(int n, String one, String few, String many) {
        int m10 = n % 10, m100 = n % 100;
        if (m10 == 1 && m100 != 11) return one;
        if (m10 >= 2 && m10 <= 4 && (m100 < 12 || m100 > 14)) return few;
        return many;
    }

    void renderInbox() {
        JSONArray m = store.msgs();
        JSONObject mail = store.mail();
        String err = mail.optString("last_error");
        status.setText(!Mail.enabled(store) ? "Уведомления не настроены" :
                (mail.optLong("last_check") > 0 ? "Проверено " + DateUtils.getRelativeTimeSpanString(mail.optLong("last_check")) : "Ещё не проверялось")
                        + (err.isEmpty() ? "" : "\n⚠ " + err));
        if (!Mail.enabled(store)) {
            TextView e = text("Сайты присылают письмо на почту о каждом новом сообщении. Приложение может читать эту почту и показывать уведомление: «Wallapop · Анна: новое сообщение».", 14, MUTED, false);
            e.setPadding(dp(2), dp(10), 0, dp(12));
            e.setLineSpacing(0, 1.2f);
            list.addView(e);
            list.addView(button("Настроить уведомления", ACCENT, 0xff002f34, v -> mailDialog()));
            return;
        }
        if (m.length() == 0) {
            TextView e = text("Пока сообщений нет. Новые появятся здесь и в уведомлениях телефона.", 14, MUTED, false);
            e.setPadding(dp(2), dp(16), 0, 0);
            list.addView(e);
        }
        for (int i = 0; i < m.length() && i < 150; i++) list.addView(msgRow(m.optJSONObject(i)));
    }

    View msgRow(JSONObject m) {
        JSONObject site = store.site(m.optString("site"));
        JSONObject a = store.account(m.optString("acct"));
        LinearLayout r = new LinearLayout(this);
        r.setPadding(dp(12), dp(10), dp(12), dp(10));
        r.setBackground(round(m.optBoolean("new") ? 0xff26222b : CARD, 14));
        r.setLayoutParams(lpTop(dp(8)));
        r.addView(siteIcon(site, 38), new LinearLayout.LayoutParams(dp(38), dp(38)));
        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        col.setPadding(dp(10), 0, 0, 0);
        LinearLayout top = new LinearLayout(this);
        TextView who = text((a == null ? site.optString("name") : a.optString("name")), 15, INK, true);
        who.setSingleLine(true);
        top.addView(who, new LinearLayout.LayoutParams(0, -2, 1));
        top.addView(text(DateUtils.getRelativeTimeSpanString(m.optLong("ts")).toString(), 11, MUTED, false));
        col.addView(top);
        if (!m.optString("code").isEmpty()) col.addView(text("Код: " + m.optString("code"), 16, ACCENT, true));
        col.addView(text(m.optString("subject"), 13, m.optBoolean("new") ? INK : MUTED, false));
        if (!m.optString("from").isEmpty()) col.addView(text(m.optString("from"), 12, MUTED, false));
        r.addView(col, new LinearLayout.LayoutParams(0, -2, 1));
        r.setOnClickListener(v -> {
            if (a != null) open(a.optString("id"));
            else { curSite = m.optString("site"); inbox = false; render(); }
        });
        r.setOnLongClickListener(v -> { if (!m.optString("code").isEmpty()) copy(m.optString("code")); return true; });
        return r;
    }

    View row(JSONObject a, JSONObject site) {
        LinearLayout r = new LinearLayout(this);
        r.setGravity(Gravity.CENTER_VERTICAL);
        r.setPadding(dp(12), dp(12), dp(12), dp(12));
        r.setBackground(round(CARD, 16));
        r.setLayoutParams(lpTop(dp(8)));

        final String id = a.optString("id");
        android.widget.FrameLayout f = new android.widget.FrameLayout(this);
        f.addView(siteIcon(site, 46), new android.widget.FrameLayout.LayoutParams(dp(46), dp(46), Gravity.CENTER));
        int un = store.unreadAcct(id);
        if (un > 0) f.addView(badge(un), new android.widget.FrameLayout.LayoutParams(-2, -2, Gravity.TOP | Gravity.END));
        r.addView(f, new LinearLayout.LayoutParams(dp(54), dp(52)));

        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        col.setPadding(dp(10), 0, dp(6), 0);
        TextView name = text(a.optString("name"), 17, INK, true);
        name.setSingleLine(true);
        name.setEllipsize(android.text.TextUtils.TruncateAt.END);
        col.addView(name);
        String sub = a.optString("login") + (a.optString("phone").isEmpty() ? "" : " · " + a.optString("phone"));
        TextView st2 = text(sub, 13, MUTED, false);
        st2.setSingleLine(true);
        st2.setEllipsize(android.text.TextUtils.TruncateAt.END);
        col.addView(st2);
        if (!a.optString("note").isEmpty()) col.addView(text(a.optString("note"), 12, MUTED, false));
        long seen = store.seen(id);
        String line = un > 0 ? "✉ новых сообщений: " + un
                : seen > 0 ? "✓ вход сохранён · " + DateUtils.getRelativeTimeSpanString(seen)
                : store.mailLogin(a) ? (store.codeBox(a) != null ? "вход через почту — код из письма подставится сам" : "вход через почту — код придёт в письме")
                : store.password(a).isEmpty() ? "без пароля — войдите один раз вручную" : "первый вход — пароль подставится сам";
        col.addView(text(line + (a.optString("mail_pass").isEmpty() ? "" : "  🔔"), 12, un > 0 ? 0xffff8a8a : seen > 0 ? OK : MUTED, un > 0));
        r.addView(col, new LinearLayout.LayoutParams(0, -2, 1));

        TextView go = button(seen > 0 ? "Перейти" : "Войти", seen > 0 ? ACCENT : 0xff2b2731, seen > 0 ? 0xff002f34 : INK, v -> open(id));
        go.setTextSize(15);
        go.setPadding(dp(14), dp(11), dp(14), dp(11));
        r.addView(go);
        r.setOnClickListener(v -> open(id));
        r.setOnLongClickListener(v -> { menu(id); return true; });
        return r;
    }

    void siteMenu(String id) {
        JSONObject s = store.site(id);
        String[] items = store.count(id) == 0 ? new String[]{"Изменить адрес страницы", "Обновить значок", "Убрать сайт из списка"}
                : new String[]{"Изменить адрес страницы", "Обновить значок"};
        dialog().setTitle(s.optString("name")).setItems(items, (d, w) -> {
            if (w == 0) {
                LinearLayout f = new LinearLayout(this);
                f.setOrientation(LinearLayout.VERTICAL);
                f.setPadding(dp(20), dp(8), dp(20), 0);
                EditText u = field(f, "Адрес (откроется по кнопке ✉ и после входа)", InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI, s.optString("url"));
                dialog().setTitle("Адрес " + s.optString("name")).setView(f).setPositiveButton("Сохранить", (d2, w2) -> {
                    String v = u.getText().toString().trim();
                    if (v.isEmpty()) return;
                    try { s.put("url", v.startsWith("http") ? v : "https://" + v); store.save(); Icons.forget(this, id); render(); } catch (Exception ignored) { }
                }).setNegativeButton("Отмена", null).show();
            } else if (w == 1) { Icons.forget(this, id); render(); }
            else if (w == 2) {
                JSONArray a = store.sites(), out = new JSONArray();
                for (int i = 0; i < a.length(); i++) if (!id.equals(a.optJSONObject(i).optString("id"))) out.put(a.optJSONObject(i));
                try { store.data.put("sites", out); store.save(); } catch (Exception ignored) { }
                if (id.equals(curSite)) curSite = null;
                render();
            }
        }).show();
    }

    // ---------- уведомления: настройка почты ----------
    void mailDialog() {
        JSONObject m = store.mail();
        LinearLayout f = new LinearLayout(this);
        f.setOrientation(LinearLayout.VERTICAL);
        f.setPadding(dp(20), dp(4), dp(20), 0);
        TextView info = text("Сайты присылают письмо о каждом новом сообщении. Приложение проверяет почту каждые 15 минут и показывает уведомление с нужным аккаунтом.\n\n"
                + "Вариант 1 — одна «главная почта», куда пересылаются письма всех аккаунтов (как в DoniniPoster на ПК).\n"
                + "Вариант 2 — у каждого аккаунта своя почта: долгое нажатие на аккаунт → «Изменить» → «Пароль почты».\n\n"
                + "Для Gmail нужен «пароль приложения» (Google → Безопасность → Пароли приложений), а не обычный пароль.", 13, MUTED, false);
        info.setLineSpacing(0, 1.15f);
        f.addView(info);
        EditText login = field(f, "Главная почта (необязательно)", InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_EMAIL_ADDRESS, m.optString("main_login"));
        EditText pass = field(f, m.optString("main_pass").isEmpty() ? "Пароль почты / пароль приложения" : "Пароль (пусто — оставить прежний)", InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD, "");
        android.widget.CheckBox on = new android.widget.CheckBox(this);
        on.setText("Показывать уведомления");
        on.setChecked(m.optBoolean("on", true));
        f.addView(on);
        ScrollView sv = new ScrollView(this);
        sv.addView(f);
        dialog().setTitle("🔔 Уведомления о сообщениях").setView(sv)
                .setPositiveButton("Сохранить и проверить", (d, w) -> {
                    try { store.setMainBox(login.getText().toString(), pass.getText().toString(), on.isChecked()); } catch (Exception e) { toast("Ошибка: " + e.getMessage()); }
                    askNotifyPermission();
                    MailJob.schedule(this);
                    if (Mail.enabled(store)) checkMail(true);
                    else toast(on.isChecked() ? "Впишите почту — главную или у аккаунтов" : "Уведомления выключены");
                    render();
                })
                .setNegativeButton("Отмена", null).show();
    }

    void askNotifyPermission() {
        if (android.os.Build.VERSION.SDK_INT >= 33 && checkSelfPermission("android.permission.POST_NOTIFICATIONS") != android.content.pm.PackageManager.PERMISSION_GRANTED)
            requestPermissions(new String[]{"android.permission.POST_NOTIFICATIONS"}, 5);
    }

    boolean mailBusy;

    void checkMail(boolean loud) {
        if (mailBusy || !Mail.enabled(store)) return;
        mailBusy = true;
        if (loud) Toast.makeText(this, "Проверяю почту…", Toast.LENGTH_SHORT).show();
        new Thread(() -> {
            int n = Mail.checkAll(this);
            ui.post(() -> {
                mailBusy = false;
                render();
                if (loud) {
                    String err = store.mail().optString("last_error");
                    toast(!err.isEmpty() ? "⚠ " + err : n > 0 ? "Новых сообщений: " + n : "Почта проверена — новых сообщений нет");
                }
            });
        }).start();
    }

    final Runnable tick = new Runnable() {
        public void run() {
            checkMail(false);
            ui.postDelayed(this, 3 * 60_000L);
        }
    };

    @Override
    protected void onPause() {
        super.onPause();
        ui.removeCallbacks(tick);
    }

    static int parse(String c, int def) {
        try { return Color.parseColor(c); } catch (Exception e) { return def; }
    }

    // ---------- открыть аккаунт ----------
    void open(String id) {
        JSONObject a = store.account(id);
        if (a == null) return;
        Toast.makeText(this, "Открываю " + a.optString("name") + "…", Toast.LENGTH_SHORT).show();
        new Thread(() -> {
            killWeb(this);
            ui.post(() -> {
                JSONObject s = store.site(a.optString("site"));
                Intent i = new Intent(this, WebActivity.class);
                i.putExtra("id", id);
                i.putExtra("name", a.optString("name"));
                i.putExtra("login", a.optString("login"));
                boolean ml = store.mailLogin(a);
                i.putExtra("pass", ml ? "" : store.password(a));
                if (ml) {
                    i.putExtra("mail_login", true);
                    String[] box = store.codeBox(a);
                    if (box != null) {
                        i.putExtra("box_login", box[0]);
                        i.putExtra("box_pass", box[1]);
                        i.putExtra("box_rcpt", box[2].isEmpty() ? "" : a.optString("login"));
                    }
                    String mt = s.optString("match");
                    i.putExtra("match", mt.length() >= 3 ? mt : "wallapop");
                    i.putExtra("site_name", s.optString("name"));
                }
                i.putExtra("url", s.optString("url", "https://www.olx.pl/myaccount/"));
                i.putExtra("home", s.optString("url", "https://www.olx.pl/"));
                i.putExtra("color", s.optString("color", "#23e5db"));
                i.putExtra("ink", s.optString("ink", "#002f34"));
                store.markSeen(id);
                // сообщения этого аккаунта — прочитаны, уведомления убираем
                android.app.NotificationManager nm = getSystemService(android.app.NotificationManager.class);
                JSONArray ms = store.msgs();
                for (int k = 0; k < ms.length(); k++)
                    if (id.equals(ms.optJSONObject(k).optString("acct"))) nm.cancel(ms.optJSONObject(k).optString("id").hashCode());
                store.markRead(id);
                startActivity(i);
            });
        }).start();
    }

    /** У процесса браузера может быть только одна папка, поэтому перед другим аккаунтом его закрываем. */
    static void killWeb(Context c) {
        ActivityManager am = (ActivityManager) c.getSystemService(ACTIVITY_SERVICE);
        for (int t = 0; t < 30; t++) {
            boolean alive = false;
            List<ActivityManager.RunningAppProcessInfo> ps = am.getRunningAppProcesses();
            if (ps != null) for (ActivityManager.RunningAppProcessInfo p : ps) {
                if (p.processName.endsWith(":web")) {
                    alive = true;
                    android.os.Process.killProcess(p.pid);
                }
            }
            if (!alive) return;
            try { Thread.sleep(80); } catch (InterruptedException ignored) { }
        }
    }

    void menu(String id) {
        JSONObject a = store.account(id);
        if (a == null) return;
        String[] items = {"Открыть", "Изменить", "Войти заново (сбросить вход)", "Копировать логин", "Копировать пароль", "Удалить"};
        dialog().setTitle(a.optString("name")).setItems(items, (d, w) -> {
            if (w == 0) open(id);
            else if (w == 1) edit(id);
            else if (w == 2) new Thread(() -> {
                killWeb(this);
                Store.wipeSession(this, id);
                store.forget(id);
                ui.post(() -> { render(); open(id); });
            }).start();
            else if (w == 3) copy(a.optString("login"));
            else if (w == 4) copy(store.password(a));
            else if (w == 5) dialog().setMessage("Удалить аккаунт «" + a.optString("name") + "» из приложения? Сам аккаунт на сайте останется.")
                        .setPositiveButton("Удалить", (d2, w2) -> new Thread(() -> {
                            killWeb(this);
                            Store.wipeSession(this, id);
                            store.remove(id);
                            ui.post(this::render);
                        }).start())
                        .setNegativeButton("Отмена", null).show();
        }).show();
    }

    void copy(String s) {
        ((ClipboardManager) getSystemService(CLIPBOARD_SERVICE)).setPrimaryClip(ClipData.newPlainText("donini", s));
        Toast.makeText(this, s.isEmpty() ? "Пусто" : "Скопировано", Toast.LENGTH_SHORT).show();
    }

    void mainMenu() {
        String[] items = {"🔔 Уведомления о сообщениях", "Вставить списком (много аккаунтов)", "Добавить свой сайт", "Сохранить копию аккаунтов в файл",
                "Загрузить копию из файла", "Загрузить с компьютера (DoniniPoster)",
                "Проверить обновления (сейчас " + Updater.currentName(this) + ")"};
        dialog().setItems(items, (d, w) -> {
            if (w == 0) mailDialog();
            else if (w == 1) bulkDialog();
            else if (w == 2) siteDialog();
            else if (w == 3) askPassword("Пароль для файла копии", "Придумайте пароль (минимум 6 символов). Без него файл не открыть.", pw -> {
                try {
                    pendingBackup = store.backup(pw);
                    Intent i = new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("application/octet-stream")
                            .putExtra(Intent.EXTRA_TITLE, "Donini_аккаунты_" + new SimpleDateFormat("yyyy-MM-dd", Locale.US).format(new Date()) + ".dnb");
                    startActivityForResult(i, REQ_SAVE);
                } catch (Exception e) { toast("Не получилось: " + e.getMessage()); }
            });
            else if (w == 4) startActivityForResult(new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*"), REQ_LOAD);
            else if (w == 5) sync();
            else if (w == 6) checkUpdate(true);
        }).show();
    }

    interface Got { void on(String s); }

    void askPassword(String title, String msg, Got got) {
        EditText e = new EditText(this);
        e.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD);
        LinearLayout f = new LinearLayout(this);
        f.setPadding(dp(20), 0, dp(20), 0);
        f.addView(e, new LinearLayout.LayoutParams(-1, -2));
        dialog().setTitle(title).setMessage(msg).setView(f)
                .setPositiveButton("OK", (d, w) -> {
                    String pw = e.getText().toString();
                    if (pw.length() < 6) toast("Пароль — минимум 6 символов");
                    else got.on(pw);
                })
                .setNegativeButton("Отмена", null).show();
    }

    @Override
    protected void onActivityResult(int req, int res, Intent data) {
        super.onActivityResult(req, res, data);
        if (res != RESULT_OK || data == null || data.getData() == null) { pendingBackup = null; return; }
        Uri u = data.getData();
        if (req == REQ_SAVE && pendingBackup != null) {
            try (OutputStream o = getContentResolver().openOutputStream(u)) {
                o.write(pendingBackup);
                toast("Копия сохранена. Пароли в ней зашифрованы вашим паролем.");
            } catch (Exception e) { toast("Не сохранилось: " + e.getMessage()); }
            pendingBackup = null;
        } else if (req == REQ_LOAD) {
            askPassword("Пароль копии", "Пароль, который вы задали при сохранении копии.", pw -> {
                try (InputStream in = getContentResolver().openInputStream(u)) {
                    int n = store.restore(readAll(in), pw);
                    render();
                    toast("Загружено аккаунтов: " + n + ". Первый вход в каждый — пароль подставится сам.");
                } catch (Exception e) { toast(e.getMessage()); }
            });
        }
    }

    static byte[] readAll(InputStream in) throws Exception {
        ByteArrayOutputStream bo = new ByteArrayOutputStream();
        byte[] buf = new byte[8192];
        int r;
        while (in != null && (r = in.read(buf)) > 0) bo.write(buf, 0, r);
        return bo.toByteArray();
    }

    // ---------- добавить / изменить ----------
    Spinner siteSpinner(LinearLayout f, List<JSONObject> sites, String selected) {
        List<String> names = new ArrayList<>();
        int sel = 0;
        for (int i = 0; i < sites.size(); i++) {
            names.add(sites.get(i).optString("name"));
            if (sites.get(i).optString("id").equals(selected)) sel = i;
        }
        Spinner s = new Spinner(this);
        s.setAdapter(new ArrayAdapter<>(this, android.R.layout.simple_spinner_dropdown_item, names));
        s.setSelection(sel);
        f.addView(s);
        return s;
    }

    void edit(String id) {
        JSONObject a = id == null ? null : store.account(id);
        LinearLayout f = new LinearLayout(this);
        f.setOrientation(LinearLayout.VERTICAL);
        f.setPadding(dp(20), dp(8), dp(20), 0);
        List<JSONObject> sites = store.boardSites();
        Spinner sp = siteSpinner(f, sites, a != null ? a.optString("site") : curSite != null ? curSite : "olx");
        EditText login = field(f, "Почта или телефон для входа", InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_EMAIL_ADDRESS, a == null ? "" : a.optString("login"));
        android.widget.CheckBox viaMail = new android.widget.CheckBox(this);
        viaMail.setText("Вход через почту — сайт присылает код в письме (пароль не нужен)");
        viaMail.setTextColor(INK);
        viaMail.setChecked(a != null ? store.mailLogin(a) : Store.siteMailLogin(sites.get(sp.getSelectedItemPosition())));
        f.addView(viaMail);
        EditText pass = field(f, a == null ? "Пароль" : "Новый пароль (пусто — оставить прежний)", InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD, "");
        if (a == null) sp.setOnItemSelectedListener(new android.widget.AdapterView.OnItemSelectedListener() {
            @Override public void onItemSelected(android.widget.AdapterView<?> p, View v, int pos, long l) { viaMail.setChecked(Store.siteMailLogin(sites.get(pos))); }
            @Override public void onNothingSelected(android.widget.AdapterView<?> p) { }
        });
        EditText name = field(f, "Название (для себя)", InputType.TYPE_CLASS_TEXT, a == null ? "" : a.optString("name"));
        EditText phone = field(f, "Телефон аккаунта (необязательно)", InputType.TYPE_CLASS_PHONE, a == null ? "" : a.optString("phone"));
        EditText note = field(f, "Заметка (необязательно)", InputType.TYPE_CLASS_TEXT, a == null ? "" : a.optString("note"));
        TextView mh = text("🔔 Уведомления: пароль от почты этого аккаунта (для Gmail — «пароль приложения»). Необязательно.", 12, MUTED, false);
        mh.setPadding(0, dp(10), 0, 0);
        f.addView(mh);
        boolean hadMail = a != null && !a.optString("mail_pass").isEmpty();
        EditText mailPass = field(f, hadMail ? "Пароль почты сохранён (пусто — оставить)" : "Пароль почты", InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD, "");
        ScrollView sv = new ScrollView(this);
        sv.addView(f);
        dialog().setTitle(a == null ? "Новый аккаунт" : "Изменить аккаунт").setView(sv)
                .setPositiveButton("Сохранить", (d, w) -> {
                    String l = login.getText().toString().trim();
                    if (l.isEmpty()) { toast("Впишите почту или телефон"); return; }
                    String site = sites.get(sp.getSelectedItemPosition()).optString("id");
                    JSONObject dup = store.find(site, l);
                    if (dup != null && (a == null || !dup.optString("id").equals(id))) { toast("Такой аккаунт уже есть: " + dup.optString("name")); return; }
                    try {
                        String nid = store.put(id, site, name.getText().toString().trim(), l, pass.getText().toString(),
                                phone.getText().toString().trim(), note.getText().toString().trim());
                        store.setVia(nid, viaMail.isChecked());
                        String mp = mailPass.getText().toString().trim();
                        if (!mp.isEmpty()) {
                            if (!l.contains("@")) toast("Для уведомлений логин аккаунта должен быть почтой");
                            store.setMailPass(nid, mp);
                            askNotifyPermission();
                            MailJob.schedule(this);
                            checkMail(true);
                        }
                        if (a != null && !a.optString("login").equalsIgnoreCase(l)) {  // другой логин — старый вход не подходит
                            new Thread(() -> { killWeb(this); Store.wipeSession(this, id); store.forget(id); ui.post(this::render); }).start();
                        }
                    } catch (Exception e) { toast("Не сохранилось: " + e.getMessage()); }
                    render();
                })
                .setNegativeButton("Отмена", null).show();
    }

    EditText field(LinearLayout f, String hint, int type, String value) {
        EditText e = new EditText(this);
        e.setHint(hint);
        e.setInputType(type);
        e.setSingleLine(true);
        e.setText(value);
        f.addView(e, new LinearLayout.LayoutParams(-1, -2));
        return e;
    }

    void bulkDialog() {
        LinearLayout f = new LinearLayout(this);
        f.setOrientation(LinearLayout.VERTICAL);
        f.setPadding(dp(20), dp(8), dp(20), 0);
        List<JSONObject> sites = store.boardSites();
        Spinner sp = siteSpinner(f, sites, curSite != null ? curSite : "olx");
        TextView hint = text("Каждый аккаунт — с новой строки:\nпочта;пароль;название\n(название можно не писать, подойдёт и почта:пароль)", 13, MUTED, false);
        hint.setPadding(0, dp(8), 0, dp(4));
        f.addView(hint);
        EditText t = new EditText(this);
        t.setHint("anna@gmail.com;pass123;Анна сумки");
        t.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_MULTI_LINE | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        t.setMinLines(5);
        t.setGravity(Gravity.TOP);
        f.addView(t, new LinearLayout.LayoutParams(-1, -2));
        dialog().setTitle("Вставить списком").setView(f)
                .setPositiveButton("Добавить", (d, w) -> {
                    try {
                        int[] r = store.bulk(sites.get(sp.getSelectedItemPosition()).optString("id"), t.getText().toString());
                        toast("Добавлено: " + r[0] + (r[1] > 0 ? ", обновлено: " + r[1] : ""));
                    } catch (Exception e) { toast("Ошибка: " + e.getMessage()); }
                    render();
                })
                .setNegativeButton("Отмена", null).show();
    }

    void siteDialog() {
        LinearLayout f = new LinearLayout(this);
        f.setOrientation(LinearLayout.VERTICAL);
        f.setPadding(dp(20), dp(8), dp(20), 0);
        EditText name = field(f, "Название, например vinted.de", InputType.TYPE_CLASS_TEXT, "");
        EditText url = field(f, "Адрес страницы входа или кабинета", InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI, "");
        dialog().setTitle("Свой сайт").setView(f)
                .setPositiveButton("Добавить", (d, w) -> {
                    String n = name.getText().toString().trim(), u = url.getText().toString().trim();
                    if (n.isEmpty()) { toast("Впишите название"); return; }
                    try {
                        store.addSite(n, u.isEmpty() ? (n.contains(".") ? n : n + ".com") : u);
                        toast("Сайт добавлен — выберите его при добавлении аккаунта");
                    } catch (Exception e) { toast("Ошибка: " + e.getMessage()); }
                })
                .setNegativeButton("Отмена", null).show();
    }

    // ---------- необязательно: забрать аккаунты из DoniniPoster на компьютере ----------
    void handle(Intent i) {
        if (i != null && "pl.donini.accounts.OPEN".equals(i.getAction())) {  // нажали на уведомление
            String acct = i.getStringExtra("open_acct"), site = i.getStringExtra("open_site");
            i.setAction(null);
            if (acct != null && !acct.isEmpty() && store.account(acct) != null) open(acct);
            else { inbox = true; render(); }
            return;
        }
        if (i != null && "pl.donini.accounts.UPDATE".equals(i.getAction())) {  // нажали на уведомление «Новая версия»
            i.setAction(null);
            checkUpdate(true);
            return;
        }
        if (i != null && Updater.ACTION.equals(i.getAction())) {
            String m = Updater.onResult(this, i);
            if (m != null) toast(m);
            i.setAction(null);
            return;
        }
        Uri u = i == null ? null : i.getData();
        if (u == null || !"donini".equals(u.getScheme())) return;
        String base = u.getQueryParameter("u"), key = u.getQueryParameter("k");
        if (base == null || key == null) return;
        sp.edit().putString("u", base).putString("k", key).apply();
        i.setData(null);
        sync();
    }

    void sync() {
        String base = sp.getString("u", ""), key = sp.getString("k", "");
        if (base.isEmpty()) {
            dialog().setTitle("Загрузить с компьютера")
                    .setMessage("Это необязательно — аккаунты можно добавлять прямо здесь.\n\nЕсли аккаунты уже есть в DoniniPoster на компьютере: там «Аккаунты» → «📱 Телефон» → включить доступ. Телефон — в тот же Wi‑Fi. Откройте ссылку из QR-кода и нажмите «Подключить приложение».")
                    .setPositiveButton("Понятно", null).show();
            return;
        }
        status.setText("Забираю аккаунты с компьютера…");
        new Thread(() -> {
            String err = null;
            int n = 0;
            try {
                HttpURLConnection c = (HttpURLConnection) new URL(base + "/api/accounts/phone_app?k=" + URLEncoder.encode(key, "UTF-8")).openConnection();
                c.setConnectTimeout(6000);
                c.setReadTimeout(20000);
                int code = c.getResponseCode();
                byte[] body = readAll(code < 400 ? c.getInputStream() : c.getErrorStream());
                if (code == 403) err = "Компьютер не пустил: ссылка устарела. Откройте новую из программы (Аккаунты → 📱 Телефон).";
                else if (code >= 400) err = "Ошибка программы " + code + ".";
                else n = store.merge(new JSONObject(new String(body, "UTF-8")));
            } catch (Exception e) {
                err = "Компьютер не найден: телефон должен быть в том же Wi‑Fi, а DoniniPoster — запущен.";
            }
            final String fe = err;
            final int fn = n;
            ui.post(() -> {
                render();
                toast(fe != null ? fe : "С компьютера загружено аккаунтов: " + fn);
            });
        }).start();
    }
}
