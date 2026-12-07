package pl.donini.accounts;

import android.app.job.JobInfo;
import android.app.job.JobParameters;
import android.app.job.JobScheduler;
import android.app.job.JobService;
import android.content.ComponentName;
import android.content.Context;

/** Фоновая проверка обновлений и почты раз в 15 минут (чаще Android не разрешает), и после перезагрузки телефона. */
public class MailJob extends JobService {
    static final int ID = 15;

    static void schedule(Context c) {
        JobScheduler js = c.getSystemService(JobScheduler.class);
        if (js.getPendingJob(ID) != null) return;
        js.schedule(new JobInfo.Builder(ID, new ComponentName(c, MailJob.class))
                .setPeriodic(15 * 60 * 1000L)
                .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY)
                .setPersisted(true)
                .build());
    }

    @Override
    public boolean onStartJob(JobParameters p) {
        new Thread(() -> {
            Context c = getApplicationContext();
            try { if (Mail.enabled(Store.get(c))) Mail.checkAll(c); } catch (Exception ignored) { }
            try { Updater.notifyIfNew(c); } catch (Exception ignored) { }
            jobFinished(p, false);
        }).start();
        return true;
    }

    @Override
    public boolean onStopJob(JobParameters p) { return true; }
}
