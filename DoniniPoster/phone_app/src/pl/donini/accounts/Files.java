package pl.donini.accounts;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ContentValues;
import android.content.Intent;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.CancellationSignal;
import android.os.Environment;
import android.os.ParcelFileDescriptor;
import android.print.PageRange;
import android.print.PrintAttributes;
import android.print.PrintDocumentAdapter;
import android.print.PrintDocumentInfo;
import android.print.PrintManager;
import android.provider.MediaStore;
import android.util.Base64;
import android.webkit.CookieManager;
import android.webkit.JavascriptInterface;
import android.webkit.URLUtil;
import android.webkit.WebView;
import android.widget.Toast;

import org.json.JSONObject;

import java.io.File;
import java.io.FileOutputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;

/** Скачивание файлов со страницы (этикетки посылок, PDF): сохраняет в «Загрузки» и сразу предлагает печать. */
public class Files {
    final Activity a;
    final WebView web;

    Files(Activity a, WebView web) { this.a = a; this.web = web; }

    /** Обычная ссылка на файл — качаем сами, с куками аккаунта (иначе сайт отдаст страницу входа). */
    void fromUrl(String url, String ua, String cd, String mime) {
        if (url.startsWith("blob:") || url.startsWith("data:")) { fromPage(url, URLUtil.guessFileName(url, cd, mime), mime); return; }
        toast("Скачиваю файл…");
        new Thread(() -> {
            try {
                HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
                String ck = CookieManager.getInstance().getCookie(url);
                if (ck != null) c.setRequestProperty("Cookie", ck);
                if (ua != null) c.setRequestProperty("User-Agent", ua);
                if (web.getUrl() != null) c.setRequestProperty("Referer", web.getUrl());
                c.setConnectTimeout(15000);
                c.setReadTimeout(60000);
                if (c.getResponseCode() >= 400) throw new Exception("сайт ответил " + c.getResponseCode());
                String m = c.getContentType() != null ? c.getContentType().split(";")[0].trim() : mime;
                String disp = c.getHeaderField("Content-Disposition");
                byte[] b = MainActivity.readAll(c.getInputStream());
                done(b, URLUtil.guessFileName(url, disp != null ? disp : cd, m), m);
            } catch (Exception e) {
                // напрямую не пустило (сайту нужны свои заголовки) — пробуем изнутри страницы, как сам сайт
                fromPage(url, URLUtil.guessFileName(url, cd, mime), mime);
            }
        }).start();
    }

    /** Сайты (Vinted) создают файл-blob, жмут «скачать» и сразу его удаляют — к нашему чтению его уже нет.
     *  Поэтому на каждой странице запоминаем созданные blob'ы и откладываем их удаление на минуту. */
    static final String HOOK = "(function(){if(window.__dnHook)return;window.__dnHook=1;window.__dnBlobs={};"
            + "var c=URL.createObjectURL.bind(URL),r=URL.revokeObjectURL.bind(URL);"
            + "URL.createObjectURL=function(b){var u=c(b);try{if(b instanceof Blob)window.__dnBlobs[u]=b}catch(e){}return u};"
            + "URL.revokeObjectURL=function(u){setTimeout(function(){r(u);delete window.__dnBlobs[u]},60000)};})()";

    /** blob:/data: ссылки живут только внутри страницы — читаем их скриптом страницы и передаём сюда. */
    void fromPage(String url, String name, String mime) {
        String js = "(function(u,n){function send(b){var r=new FileReader();r.onloadend=function(){DNF.file(r.result,n,b.type||'')};r.readAsDataURL(b)}"
                + "var k=window.__dnBlobs&&window.__dnBlobs[u];if(k){send(k);return}"
                + "var x=new XMLHttpRequest();x.open('GET',u);x.responseType='blob';"
                + "x.withCredentials=true;x.onload=function(){if(x.status>=400){DNF.fail('сайт ответил '+x.status);return}send(x.response)};"
                + "x.onerror=function(){DNF.fail('файл уже удалён страницей — нажмите кнопку ещё раз')};x.send();})(" + JSONObject.quote(url) + "," + JSONObject.quote(name) + ")";
        a.runOnUiThread(() -> web.evaluateJavascript(js, null));
    }

    @JavascriptInterface
    public void file(String dataUrl, String name, String mime) {
        try {
            int comma = dataUrl.indexOf(',');
            byte[] b = Base64.decode(dataUrl.substring(comma + 1), Base64.DEFAULT);
            if (mime == null || mime.isEmpty()) mime = dataUrl.substring(5, Math.max(5, dataUrl.indexOf(';')));
            if (name == null || name.isEmpty() || name.endsWith(".bin")) name = "plik" + (mime.contains("pdf") ? ".pdf" : "");
            done(b, name, mime);
        } catch (Exception e) { toast("Не скачалось: " + e.getMessage()); }
    }

    @JavascriptInterface
    public void fail(String why) { toast("Не скачалось (" + why + ")"); }

    void done(byte[] b, String name, String mime) throws Exception {
        boolean pdf = (mime != null && mime.contains("pdf")) || name.toLowerCase().endsWith(".pdf") || (b.length > 4 && b[0] == '%' && b[1] == 'P' && b[2] == 'D' && b[3] == 'F');
        if (pdf) { mime = "application/pdf"; if (!name.toLowerCase().endsWith(".pdf")) name = name.replaceAll("\\.[^.]*$", "") + ".pdf"; }
        final String fm = mime == null || mime.isEmpty() ? "application/octet-stream" : mime, fn = name;
        Uri uri = save(b, fn, fm);
        a.runOnUiThread(() -> {
            AlertDialog.Builder d = new AlertDialog.Builder(a, AlertDialog.THEME_DEVICE_DEFAULT_DARK)
                    .setTitle("Файл скачан")
                    .setMessage(fn + "\nСохранён в «Загрузки».")
                    .setNegativeButton("Открыть", (x, w) -> open(uri, fm));
            if (pdf) d.setPositiveButton("🖨 Печать", (x, w) -> print(b, fn));
            d.setNeutralButton("Поделиться", (x, w) -> share(uri, fm)).show();
        });
    }

    Uri save(byte[] b, String name, String mime) throws Exception {
        if (Build.VERSION.SDK_INT >= 29) {
            ContentValues v = new ContentValues();
            v.put(MediaStore.Downloads.DISPLAY_NAME, name);
            v.put(MediaStore.Downloads.MIME_TYPE, mime);
            Uri u = a.getContentResolver().insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, v);
            try (OutputStream o = a.getContentResolver().openOutputStream(u)) { o.write(b); }
            return u;
        }
        // shortcut: на Android 9 файл в папке приложения и file:// ссылка (без FileProvider), обновить, если будут такие телефоны
        android.os.StrictMode.setVmPolicy(new android.os.StrictMode.VmPolicy.Builder().build());
        File f = new File(a.getExternalFilesDir(Environment.DIRECTORY_DOWNLOADS), name);
        try (OutputStream o = new FileOutputStream(f)) { o.write(b); }
        return Uri.fromFile(f);
    }

    void open(Uri u, String mime) {
        try {
            a.startActivity(new Intent(Intent.ACTION_VIEW).setDataAndType(u, mime).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_ACTIVITY_NEW_TASK));
        } catch (Exception e) { toast("Нет программы, чтобы открыть этот файл — он в «Загрузках»"); }
    }

    void share(Uri u, String mime) {
        Intent i = new Intent(Intent.ACTION_SEND).setType(mime).putExtra(Intent.EXTRA_STREAM, u).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        a.startActivity(Intent.createChooser(i, "Поделиться"));
    }

    /** Печать PDF средствами Android (принтер по Wi‑Fi, «Сохранить как PDF» и т.д.). */
    void print(byte[] pdf, String name) {
        PrintManager pm = (PrintManager) a.getSystemService(Activity.PRINT_SERVICE);
        pm.print(name, new PrintDocumentAdapter() {
            @Override
            public void onLayout(PrintAttributes o, PrintAttributes n, CancellationSignal cs, LayoutResultCallback cb, Bundle extras) {
                if (cs.isCanceled()) { cb.onLayoutCancelled(); return; }
                cb.onLayoutFinished(new PrintDocumentInfo.Builder(name).setContentType(PrintDocumentInfo.CONTENT_TYPE_DOCUMENT).build(), true);
            }

            @Override
            public void onWrite(PageRange[] pages, ParcelFileDescriptor dest, CancellationSignal cs, WriteResultCallback cb) {
                try (OutputStream o = new FileOutputStream(dest.getFileDescriptor())) {
                    o.write(pdf);
                    cb.onWriteFinished(new PageRange[]{PageRange.ALL_PAGES});
                } catch (Exception e) { cb.onWriteFailed(e.getMessage()); }
            }
        }, null);
    }

    void toast(String s) { a.runOnUiThread(() -> Toast.makeText(a, s, Toast.LENGTH_LONG).show()); }
}
