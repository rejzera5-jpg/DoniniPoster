package pl.donini.accounts;

import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.net.Uri;

import org.json.JSONObject;

import java.io.File;
import java.io.FileOutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** Значки сайтов: берутся с самого сайта (apple-touch-icon / favicon) и хранятся на телефоне. */
public class Icons {
    static final Map<String, Bitmap> mem = new HashMap<>();
    static final Set<String> loading = new HashSet<>();

    static File file(Context c, String id) {
        File d = new File(c.getFilesDir(), "icons");
        d.mkdirs();
        return new File(d, id.replaceAll("[^A-Za-z0-9_]", "_") + ".png");
    }

    /** Значок или null (тогда рисуем буквы). Если значка ещё нет — скачивает в фоне и вызывает done. */
    static Bitmap get(Context c, JSONObject site, Runnable done) {
        String id = site.optString("id");
        if (mem.containsKey(id)) return mem.get(id);
        File f = file(c, id);
        if (f.exists() && f.length() > 0) {
            Bitmap b = BitmapFactory.decodeFile(f.getPath());
            mem.put(id, b);
            return b;
        }
        File miss = new File(f.getPath() + ".miss");
        if (miss.exists() && System.currentTimeMillis() - miss.lastModified() < 3 * 86400_000L) { mem.put(id, null); return null; }
        synchronized (loading) {
            if (loading.contains(id)) return null;
            loading.add(id);
        }
        String url = site.optString("url");
        new Thread(() -> {
            Bitmap b = fetch(url);
            try {
                if (b != null) try (FileOutputStream o = new FileOutputStream(f)) { b.compress(Bitmap.CompressFormat.PNG, 100, o); }
                else new FileOutputStream(miss).close();
            } catch (Exception ignored) { }
            mem.put(id, b);
            synchronized (loading) { loading.remove(id); }
            if (b != null && done != null) done.run();
        }).start();
        return null;
    }

    static void forget(Context c, String id) {
        mem.remove(id);
        file(c, id).delete();
        new File(file(c, id).getPath() + ".miss").delete();
    }

    static Bitmap fetch(String pageUrl) {
        try {
            Uri u = Uri.parse(pageUrl);
            String base = u.getScheme() + "://" + u.getHost();
            List<String> cand = new ArrayList<>();
            try {
                String html = new String(MainActivity.readAll(open(base + "/").getInputStream()), "UTF-8");
                Matcher m = Pattern.compile("<link[^>]+>", Pattern.CASE_INSENSITIVE).matcher(html);
                List<String> other = new ArrayList<>();
                while (m.find()) {
                    String tag = m.group();
                    Matcher rel = Pattern.compile("rel=[\"']([^\"']+)", Pattern.CASE_INSENSITIVE).matcher(tag);
                    Matcher href = Pattern.compile("href=[\"']([^\"']+)", Pattern.CASE_INSENSITIVE).matcher(tag);
                    if (!rel.find() || !href.find() || !rel.group(1).toLowerCase().contains("icon")) continue;
                    String h = href.group(1).replace("&amp;", "&");
                    if (h.toLowerCase().contains(".svg")) continue;
                    String abs = h.startsWith("//") ? "https:" + h : h.startsWith("http") ? h : base + (h.startsWith("/") ? "" : "/") + h;
                    if (rel.group(1).toLowerCase().contains("apple")) cand.add(abs); else other.add(abs);
                }
                cand.addAll(other);
            } catch (Exception ignored) { }
            cand.add(base + "/apple-touch-icon.png");
            cand.add(base + "/favicon.ico");
            Bitmap best = null;
            for (String c : cand) {
                try {
                    HttpURLConnection h = open(c);
                    if (h.getResponseCode() != 200) continue;
                    byte[] d = MainActivity.readAll(h.getInputStream());
                    Bitmap b = BitmapFactory.decodeByteArray(d, 0, d.length);
                    if (b != null && b.getWidth() >= 16 && (best == null || b.getWidth() > best.getWidth())) best = b;
                    if (best != null && best.getWidth() >= 96) break;
                } catch (Exception ignored) { }
            }
            return best;
        } catch (Exception e) {
            return null;
        }
    }

    static HttpURLConnection open(String url) throws Exception {
        HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
        c.setConnectTimeout(7000);
        c.setReadTimeout(12000);
        c.setInstanceFollowRedirects(true);
        c.setRequestProperty("User-Agent", "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Mobile Safari/537.36");
        return c;
    }
}
