package fr.perso.phonerelay;

import android.content.Context;
import android.net.wifi.WifiManager;
import android.os.PowerManager;
import android.util.Log;

/** Verrouillage WiFi HIGH-PERF (v22) : empêche Android de mettre le WiFi
 * en standby quand l'écran s'éteint — le canal radio reste vivant. */
class WifiKeeper {
    private WifiManager.WifiLock wifiLock;
    private PowerManager.WakeLock cpuLock;

    void tenir(Context ctx) {
        try {
            WifiManager wm = (WifiManager)
                    ctx.getApplicationContext().getSystemService(Context.WIFI_SERVICE);
            wifiLock = wm.createWifiLock(WifiManager.WIFI_MODE_FULL_HIGH_PERF,
                    "PhonoRelay:wifi");
            wifiLock.setReferenceCounted(false);
            wifiLock.acquire();

            PowerManager pm = (PowerManager)
                    ctx.getSystemService(Context.POWER_SERVICE);
            cpuLock = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK,
                    "PhonoRelay:cpu");
            cpuLock.setReferenceCounted(false);
            cpuLock.acquire();
            Log.i(MediaService.TAG, "WiFiKeeper : wifi HIGH_PERF + cpu tenus "
                    + "(plus de standby pendant la veille)");
        } catch (Exception e) {
            Log.e(MediaService.TAG, "wifikeeper: " + e);
        }
    }

    void relacher() {
        try { if (wifiLock != null && wifiLock.isHeld()) wifiLock.release();
              if (cpuLock != null && cpuLock.isHeld()) cpuLock.release(); }
        catch (Exception ignored) {}
    }
}
