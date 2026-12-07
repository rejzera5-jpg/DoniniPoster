package pl.donini.accounts;

import android.app.Activity;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageInfo;
import android.content.pm.PackageInstaller;
import android.net.Uri;
import android.os.Build;
import android.provider.Settings;

import org.json.JSONObject;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;

/** Обновления приложения: GitHub (через любой интернет) и программа на компьютере (домашний Wi‑Fi). */
public class Updater {
    static final String GITHUB = "https://raw.githubusercontent.com/rejzera5-jpg/DoniniPoster/main/DoniniPoster/app/web/";
    static final String ACTION = "pl.donini.accounts.INSTALL";

    static long current(Context c) {
        try {
            PackageInfo p = c.getPackageManager().getPackageInfo(c.getPackageName(), 0);
            return Build.VERSION.SDK_INT >= 28 ? p.getLongVersionCode() : p.versionCode;
        } catch (Exception e) {
            return 0;
        }
    }

    static String currentName(Context c) {
        try { return c.getPackageManager().getPackageInfo(c.getPackageName(), 0).versionName; } catch (Exception e) { return "?"; }
    }

    static HttpURLConnection conn(String url) throws Exception {
        HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
        c.setConnectTimeout(7000);
        c.setReadTimeout(30000);
        c.setUseCaches(false);
        c.setRequestProperty("Cache-Control", "no-cache");
        return c;
    }

    static JSONObject info(String json, String apk) throws Exception {
        HttpURLConnection c = conn(json + "?t=" + System.currentTimeMillis());
        if (c.getResponseCode() != 200) throw new Exception("HTTP " + c.getResponseCode());
        JSONObject o = new JSONObject(new String(MainActivity.readAll(c.getInputStream()), "UTF-8"));
        o.put("apk", apk);
        return o;
    }

    /** Самая новая версия из доступных источников или null, если обновлений нет. */
    static JSONObject check(Context ctx) {
        SharedPreferences pc = ctx.getSharedPreferences("pc", Context.MODE_PRIVATE);
        JSONObject best = null;
        String[][] src = {
                {GITHUB + "DoniniAccounts.json", GITHUB + "DoniniAccounts.apk"},
                {pc.getString("u", "").isEmpty() ? null : pc.getString("u", "") + "/m/app.json", pc.getString("u", "") + "/m/app.apk"},
        };
        for (String[] s : src) {
            if (s[0] == null) continue;
            try {
                JSONObject o = info(s[0], s[1]);
                if (best == null || o.optLong("versionCode") > best.optLong("versionCode")) best = o;
            } catch (Exception ignored) { }
        }
        ctx.getSharedPreferences("upd", Context.MODE_PRIVATE).edit().putLong("checked", System.currentTimeMillis()).apply();
        return best != null && best.optLong("versionCode") > current(ctx) ? best : null;
    }

    /** Из фона: есть новая версия — уведомление (один раз на версию); нажатие открывает окно «Обновить». */
    static void notifyIfNew(Context c) {
        JSONObject u = check(c);
        if (u == null) return;
        SharedPreferences sp = c.getSharedPreferences("upd", Context.MODE_PRIVATE);
        long v = u.optLong("versionCode");
        if (sp.getLong("notified", 0) >= v) return;
        sp.edit().putLong("notified", v).apply();
        NotificationManager nm = c.getSystemService(NotificationManager.class);
        if (nm.getNotificationChannel("upd") == null)
            nm.createNotificationChannel(new NotificationChannel("upd", "Обновления приложения", NotificationManager.IMPORTANCE_DEFAULT));
        Intent i = new Intent(c, MainActivity.class).setAction("pl.donini.accounts.UPDATE").addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);
        nm.notify(777, new Notification.Builder(c, "upd")
                .setSmallIcon(android.R.drawable.stat_sys_download_done)
                .setContentTitle("Новая версия " + u.optString("versionName"))
                .setContentText("Нажмите, чтобы обновить")
                .setAutoCancel(true)
                .setContentIntent(PendingIntent.getActivity(c, 777, i, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE))
                .build());
    }

    /** Скачать и поставить. Возвращает текст ошибки или null. */
    static String install(Activity a, JSONObject upd) {
        File f = new File(a.getCacheDir(), "update.apk");
        try {
            HttpURLConnection c = conn(upd.getString("apk") + "?t=" + System.currentTimeMillis());
            if (c.getResponseCode() != 200) return "Не скачалось (HTTP " + c.getResponseCode() + ")";
            try (InputStream in = c.getInputStream(); OutputStream o = new FileOutputStream(f)) {
                byte[] b = new byte[16384];
                int r;
                while ((r = in.read(b)) > 0) o.write(b, 0, r);
            }
            PackageInfo p = a.getPackageManager().getPackageArchiveInfo(f.getPath(), 0);
            if (p == null || !a.getPackageName().equals(p.packageName)) return "Скачанный файл повреждён — попробуйте ещё раз";
            if ((Build.VERSION.SDK_INT >= 28 ? p.getLongVersionCode() : p.versionCode) <= current(a)) return "Уже стоит последняя версия";

            PackageInstaller pi = a.getPackageManager().getPackageInstaller();
            PackageInstaller.SessionParams sp = new PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL);
            sp.setAppPackageName(a.getPackageName());
            if (Build.VERSION.SDK_INT >= 31) sp.setRequireUserAction(PackageInstaller.SessionParams.USER_ACTION_NOT_REQUIRED);
            int id = pi.createSession(sp);
            try (PackageInstaller.Session s = pi.openSession(id)) {
                try (InputStream in = new FileInputStream(f); OutputStream o = s.openWrite("app.apk", 0, f.length())) {
                    byte[] b = new byte[16384];
                    int r;
                    while ((r = in.read(b)) > 0) o.write(b, 0, r);
                    s.fsync(o);
                }
                Intent back = new Intent(a, MainActivity.class).setAction(ACTION);
                int fl = PendingIntent.FLAG_UPDATE_CURRENT | (Build.VERSION.SDK_INT >= 31 ? PendingIntent.FLAG_MUTABLE : 0);
                s.commit(PendingIntent.getActivity(a, 1, back, fl).getIntentSender());
            }
            return null;
        } catch (Exception e) {
            return "Не обновилось: " + e.getMessage();
        }
    }

    static boolean canInstall(Activity a) { return a.getPackageManager().canRequestPackageInstalls(); }

    static void askPermission(Activity a) {
        a.startActivity(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:" + a.getPackageName())));
    }

    /** Ответ установщика Android (приходит в MainActivity). Возвращает текст для пользователя или null. */
    static String onResult(Activity a, Intent i) {
        int st = i.getIntExtra(PackageInstaller.EXTRA_STATUS, -999);
        if (st == PackageInstaller.STATUS_PENDING_USER_ACTION) {
            Intent confirm = i.getParcelableExtra(Intent.EXTRA_INTENT);
            if (confirm != null) a.startActivity(confirm.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
            return null;
        }
        if (st == PackageInstaller.STATUS_SUCCESS) return "Приложение обновлено";
        if (st == PackageInstaller.STATUS_FAILURE_ABORTED) return "Обновление отменено";
        String m = i.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE);
        return "Не обновилось" + (m == null ? "" : ": " + m);
    }
}
