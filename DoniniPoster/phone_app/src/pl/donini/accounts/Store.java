package pl.donini.accounts;

import android.content.Context;
import android.content.SharedPreferences;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.Base64;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.File;
import java.nio.charset.StandardCharsets;
import java.security.KeyStore;
import java.security.SecureRandom;
import java.util.ArrayList;
import java.util.List;

import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.SecretKeyFactory;
import javax.crypto.spec.GCMParameterSpec;
import javax.crypto.spec.PBEKeySpec;
import javax.crypto.spec.SecretKeySpec;

/** Аккаунты на телефоне. Пароли зашифрованы ключом Android Keystore (его нельзя вынуть из телефона). */
public class Store {
    static final String PREFS = "donini";
    static final String KEY_ALIAS = "donini_accounts";
    static final String[][] PRESETS = {
            // id, название, адрес «сообщения / мой аккаунт», цвет, цвет букв, буквы, слово в адресе отправителя писем
            {"olx", "OLX.pl", "https://www.olx.pl/myaccount/answers/", "#23e5db", "#002f34", "OLX", "olx"},
            {"wallapop", "Wallapop", "https://es.wallapop.com/app/chat", "#13c1ac", "#ffffff", "W", "wallapop"},
            {"vinted", "Vinted", "https://www.vinted.pl/inbox", "#09b1ba", "#ffffff", "V", "vinted"},
            {"milanuncios", "Milanuncios", "https://www.milanuncios.com/mis-mensajes/", "#f28c00", "#ffffff", "M", "milanuncios"},
            {"kleinanzeigen", "Kleinanzeigen", "https://www.kleinanzeigen.de/m-nachrichten.html", "#86b817", "#ffffff", "K", "kleinanzeigen"},
            {"marktplaats", "Marktplaats", "https://www.marktplaats.nl/messages", "#eda566", "#1b1b1b", "MP", "marktplaats"},
            {"2dehands", "2dehands", "https://www.2dehands.be/messages", "#ff6a00", "#ffffff", "2dh", "2dehands"},
            {"willhaben", "willhaben", "https://www.willhaben.at/iad/messaging", "#00a1e0", "#ffffff", "wh", "willhaben"},
            {"njuskalo", "Njuškalo", "https://www.njuskalo.hr/moj-njuskalo/", "#ffcc00", "#1b1b1b", "N", "njuskalo"},
            {"vatera", "Vatera", "https://www.vatera.hu/", "#e5007d", "#ffffff", "Va", "vatera"},
            {"jofogas", "Jófogás", "https://www.jofogas.hu/", "#1c8bd6", "#ffffff", "J", "jofogas"},
            {"sbazar", "Sbazar", "https://www.sbazar.cz/", "#ff3366", "#ffffff", "S", "sbazar"},
            {"allegro", "Allegro", "https://allegro.pl/moje-allegro", "#ff5a00", "#ffffff", "A", "allegro"},
            {"olx_pt", "OLX.pt", "https://www.olx.pt/myaccount/answers/", "#23e5db", "#002f34", "PT", "olx"},
            {"olx_ro", "OLX.ro", "https://www.olx.ro/myaccount/answers/", "#23e5db", "#002f34", "RO", "olx"},
            {"olx_bg", "OLX.bg", "https://www.olx.bg/myaccount/answers/", "#23e5db", "#002f34", "BG", "olx"},
            {"olx_ua", "OLX.ua", "https://www.olx.ua/myaccount/answers/", "#23e5db", "#002f34", "UA", "olx"},
            {"publi24", "Publi24", "https://www.publi24.ro/", "#e30613", "#ffffff", "P", "publi24"},
    };
    static final String[] COLORS = {"#7c5cff", "#ff5a7a", "#ffb020", "#2fb36d", "#3b82f6", "#e5484d", "#14b8a6"};

    static Store one;

    /** Один общий экземпляр на приложение: им пользуются и экраны, и фоновая проверка почты. */
    public static synchronized Store get(Context c) {
        if (one == null) one = new Store(c.getApplicationContext());
        return one;
    }

    final SharedPreferences sp;
    public JSONObject data;

    private Store(Context c) {
        sp = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        try {
            data = new JSONObject(sp.getString("data", "{}"));
        } catch (Exception e) {
            data = new JSONObject();
        }
        try {
            if (!data.has("sites")) data.put("sites", new JSONArray());
            if (!data.has("accounts")) data.put("accounts", new JSONArray());
            if (!data.has("seen")) data.put("seen", new JSONObject());
            if (!data.has("msgs")) data.put("msgs", new JSONArray());
            if (!data.has("mail")) data.put("mail", new JSONObject());
            if (!data.has("uids")) data.put("uids", new JSONObject());
            // новые сайты из списка добавляются и у тех, кто ставил старую версию
            for (String[] p : PRESETS) {
                JSONObject s = site(p[0]);
                if (s.length() == 0) sites().put(siteObj(p[0], p[1], p[2], p[3], p[4], p[5]).put("match", p[6]));
                else if (!s.has("match")) s.put("match", p[6]);
            }
            // старое название «olx.pl» → «OLX.pl», «olx» в списке — первым
            JSONArray s = sites();
            for (int i = 0; i < s.length(); i++) {
                JSONObject x = s.optJSONObject(i);
                if (!x.has("match")) x.put("match", x.optString("name").toLowerCase().split("[. ]")[0]);
            }
        } catch (Exception ignored) { }
    }

    static JSONObject siteObj(String id, String name, String url, String color, String ink, String letter) throws Exception {
        JSONObject s = new JSONObject();
        s.put("id", id); s.put("name", name); s.put("url", url);
        s.put("color", color); s.put("ink", ink); s.put("letter", letter);
        return s;
    }

    public synchronized void save() {
        sp.edit().putString("data", data.toString()).apply();
    }

    public int count(String site) {
        int n = 0;
        for (int i = 0; i < accounts().length(); i++) if (site.equals(accounts().optJSONObject(i).optString("site"))) n++;
        return n;
    }

    // ---------- сообщения (из писем сайтов) ----------
    public JSONArray msgs() { return data.optJSONArray("msgs"); }
    public JSONObject mail() { return data.optJSONObject("mail"); }

    public synchronized void addMsg(JSONObject m) {
        try {
            JSONArray a = msgs(), out = new JSONArray();
            out.put(m);
            for (int i = 0; i < a.length() && out.length() < 300; i++) out.put(a.optJSONObject(i));
            data.put("msgs", out);
        } catch (Exception ignored) { }
    }

    public int unreadAcct(String id) {
        int n = 0;
        for (int i = 0; i < msgs().length(); i++) { JSONObject m = msgs().optJSONObject(i); if (m.optBoolean("new") && id.equals(m.optString("acct"))) n++; }
        return n;
    }

    public int unreadSite(String site) {
        int n = 0;
        for (int i = 0; i < msgs().length(); i++) { JSONObject m = msgs().optJSONObject(i); if (m.optBoolean("new") && site.equals(m.optString("site"))) n++; }
        return n;
    }

    public int unread() {
        int n = 0;
        for (int i = 0; i < msgs().length(); i++) if (msgs().optJSONObject(i).optBoolean("new")) n++;
        return n;
    }

    public synchronized void markRead(String acct) {
        try {
            for (int i = 0; i < msgs().length(); i++) {
                JSONObject m = msgs().optJSONObject(i);
                if (acct == null || acct.equals(m.optString("acct"))) m.put("new", false);
            }
        } catch (Exception ignored) { }
        save();
    }

    public synchronized void setMailPass(String id, String pass) throws Exception {
        JSONObject a = account(id);
        if (a == null) return;
        if (pass == null || pass.isEmpty()) a.remove("mail_pass");
        else a.put("mail_pass", enc(pass.replace(" ", "")));
        save();
    }

    public synchronized void setMainBox(String login, String pass, boolean on) throws Exception {
        JSONObject m = mail();
        m.put("main_login", login.trim());
        if (pass != null && !pass.isEmpty()) m.put("main_pass", enc(pass.replace(" ", "")));
        if (login.trim().isEmpty()) m.remove("main_pass");
        m.put("on", on);
        save();
    }

    /** Gmail не различает точки и «+метки» в адресе. */
    static String norm(String addr) {
        String a = addr == null ? "" : addr.trim().toLowerCase();
        int at = a.indexOf('@');
        if (at < 0) return a;
        String u = a.substring(0, at), d = a.substring(at + 1);
        int plus = u.indexOf('+');
        if (plus >= 0) u = u.substring(0, plus);
        if (d.equals("gmail.com") || d.equals("googlemail.com")) { u = u.replace(".", ""); d = "gmail.com"; }
        return u + "@" + d;
    }

    public JSONArray sites() { return data.optJSONArray("sites"); }
    public JSONArray accounts() { return data.optJSONArray("accounts"); }

    /** Сайты, куда можно добавить аккаунт (почту Gmail во встроенный браузер Google не пускает). */
    public List<JSONObject> boardSites() {
        List<JSONObject> out = new ArrayList<>();
        JSONArray s = sites();
        for (int i = 0; i < s.length(); i++) if (!s.optJSONObject(i).optBoolean("mail")) out.add(s.optJSONObject(i));
        return out;
    }

    public JSONObject site(String id) {
        JSONArray s = sites();
        for (int i = 0; i < s.length(); i++) if (id.equals(s.optJSONObject(i).optString("id"))) return s.optJSONObject(i);
        return new JSONObject();
    }

    public JSONObject account(String id) {
        JSONArray a = accounts();
        for (int i = 0; i < a.length(); i++) if (id.equals(a.optJSONObject(i).optString("id"))) return a.optJSONObject(i);
        return null;
    }

    public long seen(String id) { return data.optJSONObject("seen").optLong(id, 0); }

    public void markSeen(String id) {
        try { data.optJSONObject("seen").put(id, System.currentTimeMillis()); } catch (Exception ignored) { }
        save();
    }

    public void forget(String id) {
        data.optJSONObject("seen").remove(id);
        save();
    }

    // ---------- аккаунты ----------
    /** Новый (id == null) или изменённый аккаунт. Пустой пароль при изменении = оставить прежний. */
    public String put(String id, String site, String name, String login, String pass, String phone, String note) throws Exception {
        JSONObject x = id == null ? null : account(id);
        if (x == null) {
            x = new JSONObject();
            x.put("id", "L" + System.currentTimeMillis() + (int) (Math.random() * 1000));
            accounts().put(x);
        }
        x.put("site", site);
        x.put("name", name.isEmpty() ? login.split("@")[0] : name);
        x.put("login", login);
        x.put("phone", phone);
        x.put("note", note);
        if (!pass.isEmpty()) x.put("pass", enc(pass));
        x.put("local", true);
        save();
        return x.optString("id");
    }

    public JSONObject find(String site, String login) {
        JSONArray a = accounts();
        for (int i = 0; i < a.length(); i++) {
            JSONObject x = a.optJSONObject(i);
            if (x.optString("site").equals(site) && x.optString("login").equalsIgnoreCase(login)) return x;
        }
        return null;
    }

    /** Строки «почта;пароль;название» (разделитель ; | Tab, или «почта:пароль»). Возвращает {добавлено, обновлено}. */
    public int[] bulk(String site, String text) throws Exception {
        int add = 0, upd = 0;
        for (String raw : text.split("\\r?\\n")) {
            String line = raw.trim();
            if (line.isEmpty() || line.startsWith("#")) continue;
            String[] p = line.split("\\s*[;|\\t]\\s*");
            if (p.length == 1 && line.indexOf(':') > 0 && line.indexOf(':') == line.lastIndexOf(':')) p = line.split(":");
            String login = p[0].trim(), pass = p.length > 1 ? p[1].trim() : "", name = p.length > 2 ? p[2].trim() : "";
            if (login.isEmpty()) continue;
            JSONObject old = find(site, login);
            if (old != null) {
                put(old.optString("id"), site, name.isEmpty() ? old.optString("name") : name, login, pass, old.optString("phone"), old.optString("note"));
                upd++;
            } else {
                put(null, site, name, login, pass, "", "");
                add++;
            }
        }
        return new int[]{add, upd};
    }

    public void remove(String id) {
        JSONArray a = accounts(), out = new JSONArray();
        for (int i = 0; i < a.length(); i++) if (!id.equals(a.optJSONObject(i).optString("id"))) out.put(a.optJSONObject(i));
        try { data.put("accounts", out); } catch (Exception ignored) { }
        forget(id);
    }

    public String password(JSONObject a) { return dec(a.optString("pass")); }

    // ---------- вход через почту (Wallapop и др.: код или ссылка в письме вместо пароля) ----------
    static final String VIA_MAIL = "Через почту (код из письма)";

    /** Сайт, где обычно входят без пароля — по коду из письма. */
    public static boolean siteMailLogin(JSONObject s) {
        String h = (s.optString("id") + " " + s.optString("match") + " " + s.optString("name") + " " + s.optString("url")).toLowerCase();
        return s.optBoolean("email_login") || h.contains("wallapop");
    }

    /** Этот аккаунт входит через почту: так выбрано, или (если способ не выбран) так принято на этом сайте. */
    public boolean mailLogin(JSONObject a) {
        if (a == null) return false;
        if (a.has("via")) return VIA_MAIL.equals(a.optString("via"));
        return siteMailLogin(site(a.optString("site")));
    }

    public synchronized void setVia(String id, boolean mail) {
        JSONObject a = account(id);
        if (a == null) return;
        try { a.put("via", mail ? VIA_MAIL : "Почта и пароль"); } catch (Exception ignored) { }
        save();
    }

    /** Почта, где искать письмо с кодом: {адрес, пароль, нужно ли сверять адресата (если это общая главная почта)}. */
    public String[] codeBox(JSONObject a) {
        String p = dec(a.optString("mail_pass"));
        if (!p.isEmpty() && a.optString("login").contains("@")) return new String[]{a.optString("login"), p, ""};
        String ml = mail().optString("main_login"), mp = dec(mail().optString("main_pass"));
        if (!ml.isEmpty() && !mp.isEmpty()) return new String[]{ml, mp, "1"};
        return null;
    }

    public String addSite(String name, String url) throws Exception {
        String id = "s" + System.currentTimeMillis();
        if (!url.startsWith("http")) url = "https://" + url;
        String color = COLORS[Math.abs(name.hashCode()) % COLORS.length];
        sites().put(siteObj(id, name, url, color, "#ffffff", name.substring(0, 1).toUpperCase()));
        save();
        return id;
    }

    /** Список с компьютера (DoniniPoster) — необязательно. Свои аккаунты телефона не трогаем. */
    public int merge(JSONObject pc) throws Exception {
        JSONArray in = pc.optJSONArray("accounts");
        JSONArray sites = pc.optJSONArray("sites");
        for (int j = 0; sites != null && j < sites.length(); j++) {
            JSONObject s = sites.optJSONObject(j);
            if (!s.has("match") || s.optString("match").isEmpty()) s.put("match", s.optString("name").toLowerCase().split("[. ]")[0]);
            JSONObject have = site(s.optString("id"));
            if (have.length() == 0) sites().put(s);
            else if (!s.optString("match").isEmpty()) have.put("match", s.optString("match"));  // «es.wallapop.com» раньше давало «es»
        }
        int n = 0;
        for (int i = 0; in != null && i < in.length(); i++) {
            JSONObject a = in.optJSONObject(i);
            JSONObject old = find(a.optString("site"), a.optString("login"));
            String id;
            if (old != null) {
                if (!a.optString("pass").isEmpty()) old.put("pass", enc(a.optString("pass")));
                id = old.optString("id");
            } else {
                id = put(null, a.optString("site"), a.optString("name"), a.optString("login"), a.optString("pass"), a.optString("phone"), a.optString("note"));
            }
            if (!a.optString("mail_pass").isEmpty()) setMailPass(id, a.optString("mail_pass"));
            if (!a.optString("via").isEmpty()) { JSONObject x = account(id); if (x != null) x.put("via", a.optString("via")); }
            n++;
        }
        JSONObject mb = pc.optJSONObject("main_box");
        if (mb != null && !mb.optString("login").isEmpty() && mail().optString("main_login").isEmpty())
            setMainBox(mb.optString("login"), mb.optString("pass"), true);
        data.put("synced", System.currentTimeMillis());
        save();
        return n;
    }

    // ---------- резервная копия (файл под вашим паролем) ----------
    public byte[] backup(String password) throws Exception {
        JSONObject o = new JSONObject();
        o.put("sites", sites());
        JSONArray acc = new JSONArray();
        for (int i = 0; i < accounts().length(); i++) {
            JSONObject a = new JSONObject(accounts().optJSONObject(i).toString());
            a.put("pass", password(accounts().optJSONObject(i)));
            a.put("mail_pass", dec(a.optString("mail_pass")));
            acc.put(a);
        }
        o.put("accounts", acc);
        JSONObject m = new JSONObject(mail().toString());
        m.put("main_pass", dec(m.optString("main_pass")));
        o.put("mail", m);
        o.put("made", System.currentTimeMillis());
        byte[] salt = new byte[16], iv = new byte[12];
        new SecureRandom().nextBytes(salt);
        new SecureRandom().nextBytes(iv);
        Cipher c = Cipher.getInstance("AES/GCM/NoPadding");
        c.init(Cipher.ENCRYPT_MODE, pbk(password, salt), new GCMParameterSpec(128, iv));
        byte[] ct = c.doFinal(o.toString().getBytes(StandardCharsets.UTF_8));
        JSONObject f = new JSONObject();
        f.put("donini_backup", 1);
        f.put("salt", Base64.encodeToString(salt, Base64.NO_WRAP));
        f.put("iv", Base64.encodeToString(iv, Base64.NO_WRAP));
        f.put("data", Base64.encodeToString(ct, Base64.NO_WRAP));
        return f.toString().getBytes(StandardCharsets.UTF_8);
    }

    /** Загрузить копию: добавляет аккаунты, которых нет, и обновляет пароли. Возвращает число аккаунтов в файле. */
    public int restore(byte[] file, String password) throws Exception {
        JSONObject f = new JSONObject(new String(file, StandardCharsets.UTF_8));
        if (f.optInt("donini_backup") != 1) throw new Exception("Это не файл копии аккаунтов");
        byte[] plain;
        try {
            Cipher c = Cipher.getInstance("AES/GCM/NoPadding");
            c.init(Cipher.DECRYPT_MODE, pbk(password, Base64.decode(f.getString("salt"), Base64.NO_WRAP)),
                    new GCMParameterSpec(128, Base64.decode(f.getString("iv"), Base64.NO_WRAP)));
            plain = c.doFinal(Base64.decode(f.getString("data"), Base64.NO_WRAP));
        } catch (Exception e) {
            throw new Exception("Неверный пароль копии");
        }
        JSONObject o = new JSONObject(new String(plain, StandardCharsets.UTF_8));
        JSONArray s = o.optJSONArray("sites");
        for (int i = 0; s != null && i < s.length(); i++) if (site(s.optJSONObject(i).optString("id")).length() == 0) sites().put(s.optJSONObject(i));
        JSONArray a = o.optJSONArray("accounts");
        for (int i = 0; a != null && i < a.length(); i++) {
            JSONObject x = a.optJSONObject(i);
            JSONObject old = find(x.optString("site"), x.optString("login"));
            String id = put(old == null ? null : old.optString("id"), x.optString("site"), x.optString("name"), x.optString("login"),
                    x.optString("pass"), x.optString("phone"), x.optString("note"));
            if (!x.optString("mail_pass").isEmpty()) setMailPass(id, x.optString("mail_pass"));
            if (x.has("via")) { JSONObject y = account(id); if (y != null) y.put("via", x.optString("via")); }
        }
        JSONObject m = o.optJSONObject("mail");
        if (m != null && !m.optString("main_login").isEmpty() && mail().optString("main_login").isEmpty())
            setMainBox(m.optString("main_login"), m.optString("main_pass"), m.optBoolean("on", true));
        save();
        return a == null ? 0 : a.length();
    }

    static SecretKey pbk(String password, byte[] salt) throws Exception {
        byte[] k = SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256")
                .generateSecret(new PBEKeySpec(password.toCharArray(), salt, 120000, 256)).getEncoded();
        return new SecretKeySpec(k, "AES");
    }

    // ---------- папка браузера аккаунта ----------
    public static String suffix(String id) { return "a_" + id.replaceAll("[^A-Za-z0-9_]", "_"); }

    public static void wipeSession(Context c, String id) {
        String s = suffix(id);
        File base = c.getDataDir();
        del(new File(base, "app_webview_" + s));
        del(new File(base, "app_hws_webview_" + s));
        del(new File(c.getCacheDir(), "WebView_" + s));
        del(new File(c.getCacheDir(), "webview_" + s));
    }

    static void del(File f) {
        if (f == null || !f.exists()) return;
        File[] k = f.listFiles();
        if (k != null) for (File x : k) del(x);
        f.delete();
    }

    // ---------- шифрование ----------
    static SecretKey key() throws Exception {
        KeyStore ks = KeyStore.getInstance("AndroidKeyStore");
        ks.load(null);
        if (ks.containsAlias(KEY_ALIAS)) return ((KeyStore.SecretKeyEntry) ks.getEntry(KEY_ALIAS, null)).getSecretKey();
        KeyGenerator g = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore");
        g.init(new KeyGenParameterSpec.Builder(KEY_ALIAS, KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .build());
        return g.generateKey();
    }

    static String enc(String s) {
        if (s == null || s.isEmpty()) return "";
        try {
            Cipher c = Cipher.getInstance("AES/GCM/NoPadding");
            c.init(Cipher.ENCRYPT_MODE, key());
            byte[] ct = c.doFinal(s.getBytes(StandardCharsets.UTF_8));
            return Base64.encodeToString(c.getIV(), Base64.NO_WRAP) + ":" + Base64.encodeToString(ct, Base64.NO_WRAP);
        } catch (Exception e) {
            return "";
        }
    }

    static String dec(String s) {
        if (s == null || !s.contains(":")) return "";
        try {
            String[] p = s.split(":", 2);
            Cipher c = Cipher.getInstance("AES/GCM/NoPadding");
            c.init(Cipher.DECRYPT_MODE, key(), new GCMParameterSpec(128, Base64.decode(p[0], Base64.NO_WRAP)));
            return new String(c.doFinal(Base64.decode(p[1], Base64.NO_WRAP)), StandardCharsets.UTF_8);
        } catch (Exception e) {
            return "";
        }
    }
}
