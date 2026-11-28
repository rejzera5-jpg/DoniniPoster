package pl.donini.accounts;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.util.Base64;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.charset.Charset;
import java.nio.charset.StandardCharsets;
import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Date;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

import javax.net.ssl.SSLSocket;
import javax.net.ssl.SSLSocketFactory;

/**
 * Уведомления о сообщениях: сайты (OLX, Wallapop, Vinted…) присылают на почту аккаунта письмо о каждом новом сообщении.
 * Приложение само читает почту (IMAP) и показывает уведомление с названием аккаунта. Компьютер не нужен.
 */
public class Mail {
    static final String CHANNEL = "msgs";
    static final Map<String, String> HOSTS = new HashMap<>();

    static {
        String[] h = {"gmail.com", "imap.gmail.com", "googlemail.com", "imap.gmail.com", "wp.pl", "imap.wp.pl", "o2.pl", "poczta.o2.pl",
                "interia.pl", "poczta.interia.pl", "onet.pl", "imap.poczta.onet.pl", "op.pl", "imap.poczta.onet.pl",
                "outlook.com", "outlook.office365.com", "hotmail.com", "outlook.office365.com", "live.com", "outlook.office365.com",
                "yahoo.com", "imap.mail.yahoo.com", "icloud.com", "imap.mail.me.com", "yandex.ru", "imap.yandex.ru", "mail.ru", "imap.mail.ru",
                "ukr.net", "imap.ukr.net", "gmx.com", "imap.gmx.com", "gmx.net", "imap.gmx.net", "gmx.de", "imap.gmx.net", "gmx.es", "imap.gmx.es",
                "web.de", "imap.web.de", "tlen.pl", "poczta.o2.pl", "go2.pl", "poczta.o2.pl"};
        for (int i = 0; i < h.length; i += 2) HOSTS.put(h[i], h[i + 1]);
    }

    static String host(String login) {
        String d = login.substring(login.indexOf('@') + 1).toLowerCase();
        String h = HOSTS.get(d);
        return h != null ? h : "imap." + d;
    }

    /** Ящик для проверки: login, пароль, аккаунт (если это почта одного аккаунта). */
    static class Box { String login, pass, acct; }

    static List<Box> boxes(Store s) {
        LinkedHashMap<String, Box> out = new LinkedHashMap<>();
        JSONObject m = s.mail();
        if (!m.optString("main_login").isEmpty() && !Store.dec(m.optString("main_pass")).isEmpty()) {
            Box b = new Box();
            b.login = m.optString("main_login");
            b.pass = Store.dec(m.optString("main_pass"));
            out.put(Store.norm(b.login), b);
        }
        JSONArray a = s.accounts();
        for (int i = 0; i < a.length(); i++) {
            JSONObject x = a.optJSONObject(i);
            String p = Store.dec(x.optString("mail_pass"));
            if (p.isEmpty() || !x.optString("login").contains("@") || out.containsKey(Store.norm(x.optString("login")))) continue;
            Box b = new Box();
            b.login = x.optString("login");
            b.pass = p;
            b.acct = x.optString("id");
            out.put(Store.norm(b.login), b);
        }
        return new ArrayList<>(out.values());
    }

    public static boolean enabled(Store s) { return s.mail().optBoolean("on", true) && !boxes(s).isEmpty(); }

    static Runnable onChange;  // экран обновляется, если открыт

    /** Проверить все ящики. Возвращает число новых сообщений. */
    public static synchronized int checkAll(Context c) {
        Store s = Store.get(c);
        if (!s.mail().optBoolean("on", true)) return 0;
        int n = 0;
        StringBuilder err = new StringBuilder();
        for (Box b : boxes(s)) {
            try {
                n += check(c, s, b);
            } catch (Exception e) {
                err.append(b.login).append(": ").append(explain(b.login, e)).append("\n");
            }
        }
        try {
            s.mail().put("last_check", System.currentTimeMillis());
            s.mail().put("last_error", err.toString().trim());
        } catch (Exception ignored) { }
        s.save();
        if (onChange != null) onChange.run();
        return n;
    }

    static String explain(String login, Exception e) {
        String m = String.valueOf(e.getMessage());
        if (m.contains("AUTHENTICATIONFAILED") || m.toLowerCase().contains("invalid credentials") || m.contains("LOGIN"))
            return login.contains("gmail") ? "почта не пустила — нужен «пароль приложения» Google (16 букв), а не обычный пароль"
                    : "почта не пустила — проверьте пароль и что в настройках почты включён IMAP";
        if (e instanceof java.net.UnknownHostException) return "нет интернета или неизвестная почта";
        return m.length() > 120 ? m.substring(0, 120) : m;
    }

    static int check(Context c, Store s, Box b) throws Exception {
        Imap im = new Imap(host(b.login));
        try {
            im.cmd("LOGIN " + q(b.login) + " " + q(b.pass.replace(" ", "")));
            List<String> sel = im.cmd("EXAMINE INBOX");
            String validity = "";
            for (String l : sel) { Matcher m = Pattern.compile("UIDVALIDITY (\\d+)").matcher(l); if (m.find()) validity = m.group(1); }
            JSONObject st = s.data.optJSONObject("uids").optJSONObject(Store.norm(b.login));
            long last = st != null && validity.equals(st.optString("v")) ? st.optLong("last", -1) : -1;
            List<Long> uids = new ArrayList<>();
            String since = new SimpleDateFormat("dd-MMM-yyyy", Locale.US).format(new Date(System.currentTimeMillis() - 2 * 86400_000L));
            for (String l : im.cmd(last >= 0 ? "UID SEARCH UID " + (last + 1) + ":*" : "UID SEARCH SINCE " + since)) {
                if (!l.startsWith("* SEARCH")) continue;
                for (String t : l.substring(8).trim().split("\\s+")) if (!t.isEmpty()) uids.add(Long.parseLong(t));
            }
            long max = last;
            for (long u : uids) max = Math.max(max, u);
            JSONObject ns = new JSONObject();
            ns.put("v", validity);
            ns.put("last", Math.max(max, 0));
            s.data.optJSONObject("uids").put(Store.norm(b.login), ns);
            if (last < 0) { s.save(); return 0; }  // первый раз — только запоминаем, где остановились
            List<Long> fresh = new ArrayList<>();
            for (long u : uids) if (u > last) fresh.add(u);
            if (fresh.isEmpty()) return 0;
            if (fresh.size() > 30) fresh = fresh.subList(fresh.size() - 30, fresh.size());
            StringBuilder set = new StringBuilder();
            for (long u : fresh) set.append(set.length() == 0 ? "" : ",").append(u);
            int n = 0;
            List<String> res = im.cmd("UID FETCH " + set + " (UID BODY.PEEK[HEADER.FIELDS (FROM SUBJECT TO CC DELIVERED-TO X-FORWARDED-FOR X-ORIGINAL-TO DATE)] BODY.PEEK[TEXT]<0.3000>)");
            Map<String, StringBuilder> per = new LinkedHashMap<>();
            String cur = null;
            for (String l : res) {
                Matcher m = Pattern.compile("^\\* \\d+ FETCH .*?UID (\\d+)").matcher(l);
                if (m.find()) cur = m.group(1);
                else if (l.startsWith("* ")) cur = null;
                if (cur != null) {
                    StringBuilder sb = per.get(cur);
                    if (sb == null) per.put(cur, sb = new StringBuilder());
                    sb.append(l).append("\n");
                }
            }
            for (StringBuilder raw : per.values()) {
                JSONObject msg = parse(s, b, raw.toString());
                if (msg == null) continue;
                s.addMsg(msg);
                notify(c, s, msg);
                n++;
            }
            s.save();
            return n;
        } finally {
            im.close();
        }
    }

    static String q(String v) { return "\"" + v.replace("\\", "\\\\").replace("\"", "\\\"") + "\""; }

    // ---------- разбор письма ----------
    static final Pattern ADDR = Pattern.compile("[\\w.+\\-]+@[\\w\\-]+(?:\\.[\\w\\-]+)+");
    static final Pattern CODE_WORDS = Pattern.compile("(kod|code|код|weryfik|verif|potwierdz|подтвержд|confirm|jednorazow|one-time|otp|pin|código|codigo|verifizierung|bestätig)", Pattern.CASE_INSENSITIVE);
    static final Pattern CODE = Pattern.compile("(?<![\\d\\-/.:,])(\\d{3}[ \\-]?\\d{3}|\\d{4,8})(?![\\d\\-/.:,])");

    static JSONObject parse(Store s, Box b, String raw) throws Exception {
        Map<String, List<String>> h = headers(raw);
        String from = decode(first(h, "from")), subject = decode(first(h, "subject"));
        String body = raw.contains("BODY[TEXT]") ? raw.substring(raw.indexOf("BODY[TEXT]")) : "";
        body = body.replaceAll("(?s)<(script|style).*?</\\1>", " ").replaceAll("<[^>]+>", " ").replaceAll("=\\r?\\n", "").replaceAll("\\s+", " ");
        String blob = (from + " " + subject).toLowerCase();

        // какой сайт: по адресу отправителя / теме
        JSONObject site = null;
        JSONArray sites = s.sites();
        for (int i = 0; i < sites.length(); i++) {
            String mt = sites.optJSONObject(i).optString("match");
            if (mt.length() >= 3 && blob.contains(mt) && !sites.optJSONObject(i).optBoolean("mail")) {
                // у OLX несколько стран — берём ту, где есть аккаунт с этой почтой
                if (site == null || s.count(sites.optJSONObject(i).optString("id")) > s.count(site.optString("id"))) site = sites.optJSONObject(i);
            }
        }
        String code = "";
        if (CODE_WORDS.matcher(subject + " " + body).find()) {
            Matcher m = CODE.matcher(subject + " " + body.substring(0, Math.min(body.length(), 1500)));
            while (m.find()) {
                String d = m.group(1).replaceAll("\\D", "");
                if (d.length() >= 4 && !d.matches("(19|20)\\d\\d")) { code = m.group(1); break; }
            }
        }
        if (site == null) return null;  // обычная почта (не с сайта) — не беспокоим

        // какой аккаунт: исходный адресат письма (пересылка из других почт) или сам ящик
        List<String> rc = new ArrayList<>();
        for (String k : new String[]{"x-forwarded-for", "delivered-to", "x-original-to", "to", "cc"}) {
            List<String> v = h.get(k);
            if (v != null) for (String x : v) { Matcher m = ADDR.matcher(decode(x)); while (m.find()) rc.add(Store.norm(m.group())); }
        }
        JSONObject acct = null;
        JSONArray accs = s.accounts();
        List<String> tries = new ArrayList<>(rc);
        tries.add(Store.norm(b.login));
        outer:
        for (String r : tries) {
            for (int i = 0; i < accs.length(); i++) {
                JSONObject a = accs.optJSONObject(i);
                if (Store.norm(a.optString("login")).equals(r) && a.optString("site").equals(site.optString("id"))) { acct = a; break outer; }
            }
        }
        if (acct == null) for (String r : tries) {  // тот же человек на другой стране OLX
            for (int i = 0; i < accs.length() && acct == null; i++) {
                JSONObject a = accs.optJSONObject(i);
                if (Store.norm(a.optString("login")).equals(r) && s.site(a.optString("site")).optString("match").equals(site.optString("match"))) acct = a;
            }
        }
        if (acct == null && b.acct != null) acct = s.account(b.acct);
        if (acct != null) site = s.site(acct.optString("site"));

        String fromName = from.replaceAll("<[^>]*>", "").replace("\"", "").trim();
        String snippet = body.replaceAll("^BODY\\[TEXT\\][^ ]* ?(\\{\\d+\\})?", "").trim();
        String head = snippet.substring(0, Math.min(120, snippet.length()));
        if (head.split(" ").length < 6) snippet = "";  // текст письма закодирован (base64) — не показываем мусор
        JSONObject m = new JSONObject();
        m.put("id", System.currentTimeMillis() + "" + (int) (Math.random() * 1000));
        m.put("site", site.optString("id"));
        m.put("acct", acct == null ? "" : acct.optString("id"));
        m.put("from", fromName.isEmpty() ? from : fromName);
        m.put("subject", subject);
        m.put("text", snippet.length() > 200 ? snippet.substring(0, 200) : snippet);
        m.put("code", code);
        m.put("ts", System.currentTimeMillis());
        m.put("new", true);
        return m;
    }

    static String first(Map<String, List<String>> h, String k) { List<String> v = h.get(k); return v == null || v.isEmpty() ? "" : v.get(0); }

    static Map<String, List<String>> headers(String raw) {
        Map<String, List<String>> out = new HashMap<>();
        String part = raw;
        int t = part.indexOf("BODY[TEXT]");
        if (t > 0) part = part.substring(0, t);
        String[] lines = part.split("\\r?\\n");
        String name = null;
        StringBuilder val = new StringBuilder();
        for (String l : lines) {
            if ((l.startsWith(" ") || l.startsWith("\t")) && name != null) { val.append(" ").append(l.trim()); continue; }
            if (name != null) add(out, name, val.toString());
            int c = l.indexOf(':');
            if (c > 0 && !l.startsWith("*") && l.substring(0, c).matches("[A-Za-z\\-]+")) {
                name = l.substring(0, c).toLowerCase();
                val = new StringBuilder(l.substring(c + 1).trim());
            } else name = null;
        }
        if (name != null) add(out, name, val.toString());
        return out;
    }

    static void add(Map<String, List<String>> m, String k, String v) {
        List<String> l = m.get(k);
        if (l == null) m.put(k, l = new ArrayList<>());
        l.add(v);
    }

    /** =?UTF-8?B?...?= и =?UTF-8?Q?...?= → обычный текст. */
    static String decode(String s) {
        if (s == null) return "";
        s = s.replaceAll("\\?=\\s+=\\?", "?==?");
        Matcher m = Pattern.compile("=\\?([^?]+)\\?([BbQq])\\?([^?]*)\\?=").matcher(s);
        StringBuffer out = new StringBuffer();
        while (m.find()) {
            String r;
            try {
                Charset cs = Charset.forName(m.group(1));
                byte[] bytes;
                if (m.group(2).equalsIgnoreCase("B")) bytes = Base64.decode(m.group(3), Base64.DEFAULT);
                else {
                    String qv = m.group(3).replace('_', ' ');
                    ByteArrayOutputStream bo = new ByteArrayOutputStream();
                    for (int i = 0; i < qv.length(); i++) {
                        char ch = qv.charAt(i);
                        if (ch == '=' && i + 2 < qv.length()) {
                            try { bo.write(Integer.parseInt(qv.substring(i + 1, i + 3), 16)); i += 2; continue; } catch (Exception ignored) { }
                        }
                        bo.write((byte) ch);
                    }
                    bytes = bo.toByteArray();
                }
                r = new String(bytes, cs);
            } catch (Exception e) {
                r = m.group(3);
            }
            m.appendReplacement(out, Matcher.quoteReplacement(r));
        }
        m.appendTail(out);
        return out.toString().trim();
    }

    // ---------- уведомление ----------
    static void channel(Context c) {
        NotificationManager nm = c.getSystemService(NotificationManager.class);
        if (nm.getNotificationChannel(CHANNEL) == null) {
            NotificationChannel ch = new NotificationChannel(CHANNEL, "Сообщения на аккаунтах", NotificationManager.IMPORTANCE_HIGH);
            ch.setDescription("Новые сообщения и коды с OLX, Wallapop, Vinted и других сайтов");
            nm.createNotificationChannel(ch);
        }
    }

    static void notify(Context c, Store s, JSONObject m) {
        try {
            channel(c);
            JSONObject site = s.site(m.optString("site"));
            JSONObject acct = s.account(m.optString("acct"));
            String title = site.optString("name") + (acct == null ? "" : " · " + acct.optString("name"));
            String text = !m.optString("code").isEmpty() ? "Код: " + m.optString("code") + " — " + m.optString("subject") : m.optString("subject");
            Intent i = new Intent(c, MainActivity.class).setAction("pl.donini.accounts.OPEN")
                    .putExtra("open_acct", m.optString("acct")).putExtra("open_site", m.optString("site"))
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);
            PendingIntent pi = PendingIntent.getActivity(c, m.optString("id").hashCode(), i, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
            Notification.Builder nb = new Notification.Builder(c, CHANNEL)
                    .setSmallIcon(android.R.drawable.ic_dialog_email)
                    .setContentTitle(title)
                    .setContentText(text)
                    .setStyle(new Notification.BigTextStyle().bigText(text + (m.optString("from").isEmpty() ? "" : "\n" + m.optString("from"))))
                    .setColor(MainActivity.parse(site.optString("color"), 0xff23e5db))
                    .setAutoCancel(true)
                    .setContentIntent(pi)
                    .setGroup("acc_" + m.optString("acct"));
            c.getSystemService(NotificationManager.class).notify(m.optString("id").hashCode(), nb.build());
        } catch (Exception ignored) { }
    }

    // ---------- вход через почту: найти свежее письмо сайта с кодом или ссылкой ----------
    /** С какого номера письма начнутся новые (то, что придёт после нажатия «Войти»). */
    static long uidNext(String login, String pass) throws Exception {
        Imap im = new Imap(host(login));
        try {
            im.cmd("LOGIN " + q(login) + " " + q(pass.replace(" ", "")));
            for (String l : im.cmd("STATUS INBOX (UIDNEXT)")) {
                Matcher m = Pattern.compile("UIDNEXT (\\d+)").matcher(l);
                if (m.find()) return Long.parseLong(m.group(1));
            }
            return 1;
        } finally {
            im.close();
        }
    }

    /** Результат: код, ссылка входа, тема, номер письма. */
    static class LoginMail { String code = "", link = "", subject = ""; long uid; }

    static final Pattern LOGIN_HINT = Pattern.compile("(login|log-in|signin|sign-in|auth|magic|verif|token|session|acceso|acced|iniciar|inicio|confirm|validat|otp|passwordless|logowan|anmeld)", Pattern.CASE_INSENSITIVE);
    static final Pattern LINK_BAD = Pattern.compile("(unsubscribe|wypisz|baja|darse|privacy|privacidad|help|ayuda|pomoc|\\.png|\\.jpg|\\.gif|/app/item|/item/|cookies|legal|terms|condiciones)", Pattern.CASE_INSENSITIVE);

    /**
     * Ищет среди писем с номером ≥ fromUid письмо от сайта (match в отправителе/теме).
     * rcpt — если почта общая (главная, куда пересылаются все), письмо должно быть адресовано этому аккаунту.
     */
    static LoginMail findLogin(String login, String pass, String rcpt, String match, long fromUid) throws Exception {
        Imap im = new Imap(host(login));
        try {
            im.cmd("LOGIN " + q(login) + " " + q(pass.replace(" ", "")));
            im.cmd("EXAMINE INBOX");
            List<Long> uids = new ArrayList<>();
            for (String l : im.cmd("UID SEARCH UID " + Math.max(1, fromUid) + ":*")) {
                if (!l.startsWith("* SEARCH")) continue;
                for (String t : l.substring(8).trim().split("\\s+")) if (!t.isEmpty()) { long u = Long.parseLong(t); if (u >= fromUid) uids.add(u); }
            }
            String want = rcpt == null || rcpt.isEmpty() ? null : Store.norm(rcpt);
            for (int k = uids.size() - 1, seen = 0; k >= 0 && seen < 10; k--, seen++) {
                long u = uids.get(k);
                List<String> res = im.cmd("UID FETCH " + u + " (BODY.PEEK[]<0.300000>)");
                StringBuilder sb = new StringBuilder();
                boolean in = false;
                for (String l : res) {
                    if (!in) { if (l.contains("BODY[")) in = true; continue; }
                    sb.append(l).append("\n");
                }
                String raw = sb.toString();
                int sep = raw.indexOf("\n\n");
                if (sep < 0) continue;
                Map<String, List<String>> h = headers(raw.substring(0, sep));
                String from = decode(first(h, "from")), subject = decode(first(h, "subject"));
                if (!(from + " " + subject).toLowerCase().contains(match.toLowerCase())) continue;
                if (want != null) {
                    boolean mine = false;
                    for (String key : new String[]{"x-forwarded-for", "delivered-to", "x-original-to", "to", "cc"}) {
                        List<String> v = h.get(key);
                        if (v != null) for (String x : v) { Matcher m = ADDR.matcher(decode(x)); while (m.find()) if (Store.norm(m.group()).equals(want)) mine = true; }
                    }
                    if (!mine) continue;
                }
                StringBuilder html = new StringBuilder();
                mime(raw, html);
                String all = html.toString();
                LoginMail r = new LoginMail();
                r.uid = u;
                r.subject = subject;
                String text = all.replaceAll("(?is)<(script|style|head).*?</\\1>", " ").replaceAll("<[^>]+>", " ")
                        .replaceAll("&#?\\w+;", " ").replaceAll("\\s+", " ");
                if (CODE_WORDS.matcher(subject + " " + text).find()) {
                    Matcher m = CODE.matcher(subject + " " + text.substring(0, Math.min(text.length(), 4000)));
                    while (m.find()) {
                        String d = m.group(1).replaceAll("\\D", "");
                        if (d.length() >= 4 && !d.matches("(19|20)\\d\\d")) { r.code = d; break; }
                    }
                }
                Matcher lm = Pattern.compile("href=[\"'](https?://[^\"']+)", Pattern.CASE_INSENSITIVE).matcher(all);
                while (lm.find()) {
                    String l = lm.group(1).replace("&amp;", "&");
                    if (l.toLowerCase().contains(match.toLowerCase()) && LOGIN_HINT.matcher(l).find() && !LINK_BAD.matcher(l).find()) { r.link = l; break; }
                }
                if (!r.code.isEmpty() || !r.link.isEmpty()) return r;
            }
            return null;
        } finally {
            im.close();
        }
    }

    /** Разобрать письмо (multipart, base64, quoted-printable) и сложить текст всех частей. */
    static void mime(String raw, StringBuilder out) {
        int sep = raw.indexOf("\n\n");
        String head = sep < 0 ? raw : raw.substring(0, sep), body = sep < 0 ? "" : raw.substring(sep + 2);
        Map<String, List<String>> h = headers(head);
        String ct = first(h, "content-type"), cte = first(h, "content-transfer-encoding").toLowerCase().trim();
        Matcher bm = Pattern.compile("boundary=\"?([^\";]+)\"?", Pattern.CASE_INSENSITIVE).matcher(ct);
        if (ct.toLowerCase().startsWith("multipart") && bm.find()) {
            String[] parts = body.split("(?m)^--" + Pattern.quote(bm.group(1).trim()) + "(--)?\\s*$");
            for (int i = 1; i < parts.length; i++) {
                String p = parts[i].startsWith("\n") ? parts[i].substring(1) : parts[i];
                if (!p.trim().isEmpty()) mime(p, out);
            }
            return;
        }
        if (!ct.isEmpty() && !ct.toLowerCase().startsWith("text")) return;  // картинки и вложения пропускаем
        Matcher cm = Pattern.compile("charset=\"?([\\w\\-]+)", Pattern.CASE_INSENSITIVE).matcher(ct);
        Charset cs = StandardCharsets.UTF_8;
        try { if (cm.find()) cs = Charset.forName(cm.group(1)); } catch (Exception ignored) { }
        try {
            byte[] bytes;
            if (cte.equals("base64")) bytes = Base64.decode(body.replaceAll("\\s", ""), Base64.DEFAULT);
            else if (cte.equals("quoted-printable")) {
                String s = body.replaceAll("=\\r?\\n", "");
                ByteArrayOutputStream bo = new ByteArrayOutputStream();
                for (int i = 0; i < s.length(); i++) {
                    char ch = s.charAt(i);
                    if (ch == '=' && i + 2 < s.length()) {
                        try { bo.write(Integer.parseInt(s.substring(i + 1, i + 3), 16)); i += 2; continue; } catch (Exception ignored) { }
                    }
                    if (ch < 256) bo.write((byte) ch); else bo.write(String.valueOf(ch).getBytes(StandardCharsets.UTF_8), 0, String.valueOf(ch).getBytes(StandardCharsets.UTF_8).length);
                }
                bytes = bo.toByteArray();
            } else bytes = body.getBytes(StandardCharsets.UTF_8);
            out.append(new String(bytes, cs)).append("\n");
        } catch (Exception e) {
            out.append(body).append("\n");
        }
    }

    // ---------- простой IMAP по SSL ----------
    static class Imap {
        SSLSocket sock;
        InputStream in;
        OutputStream out;
        int n = 0;

        Imap(String host) throws IOException {
            sock = (SSLSocket) SSLSocketFactory.getDefault().createSocket(host, 993);
            sock.setSoTimeout(25000);
            sock.startHandshake();
            in = new BufferedInputStream(sock.getInputStream());
            out = sock.getOutputStream();
            line();  // приветствие
        }

        String line() throws IOException {
            ByteArrayOutputStream b = new ByteArrayOutputStream();
            int c, prev = -1;
            while ((c = in.read()) >= 0) {
                if (c == '\n' && prev == '\r') break;
                b.write(c);
                prev = c;
            }
            if (c < 0 && b.size() == 0) throw new IOException("почта закрыла соединение");
            String s = new String(b.toByteArray(), StandardCharsets.UTF_8);
            return s.endsWith("\r") ? s.substring(0, s.length() - 1) : s;
        }

        List<String> cmd(String c) throws IOException {
            String tag = "a" + (++n);
            out.write((tag + " " + c + "\r\n").getBytes(StandardCharsets.UTF_8));
            out.flush();
            List<String> res = new ArrayList<>();
            while (true) {
                String l = line();
                if (l.startsWith(tag + " ")) {
                    if (!l.substring(tag.length() + 1).startsWith("OK")) throw new IOException(c.startsWith("LOGIN") ? "LOGIN " + l.substring(tag.length() + 1) : l);
                    return res;
                }
                Matcher m = Pattern.compile("\\{(\\d+)\\}$").matcher(l);
                if (m.find()) {
                    int len = Integer.parseInt(m.group(1));
                    byte[] buf = new byte[len];
                    int got = 0;
                    while (got < len) {
                        int r = in.read(buf, got, len - got);
                        if (r < 0) throw new IOException("обрыв связи");
                        got += r;
                    }
                    String lit = new String(buf, StandardCharsets.UTF_8);
                    for (String x : (l + "\n" + lit).split("\\r?\\n")) res.add(x);
                } else res.add(l);
            }
        }

        void close() {
            try { cmd("LOGOUT"); } catch (Exception ignored) { }
            try { sock.close(); } catch (Exception ignored) { }
        }
    }
}
