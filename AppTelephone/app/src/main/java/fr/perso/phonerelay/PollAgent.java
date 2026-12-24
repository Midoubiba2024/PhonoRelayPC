package fr.perso.phonerelay;

import android.content.Context;
import android.content.SharedPreferences;

/* ==================================================================
 * CANAUX F+G (v18) : Poll-Agent PULL par INTERNET (4G/5G, sans WiFi)
 * Rendez-vous (fallbacks) :
 *   1. balise UDP locale (couverte par MediaService)
 *   2. CANAL F : TUNNEL cloudflare du PC (http://xxx.trycloudflare.com)
 *   3. CANAL G : TAILSCALE direct (http://100.x.y.z:8888)
 * Memorisation : a chaque balise UDP du PC (rendezvous announced).
 * Declenchement : boot + alarme 6 h + wake.
 */
class PollAgent {

    /** Lance l'interrogation (F puis G) — bloque jamais longuement. */
    static void interroger(Context ctx) {
        SharedPreferences p = ctx.getSharedPreferences("phonerelay",
                Context.MODE_PRIVATE);
        String tunnel = p.getString("dernier_tunnel", null);
        String ts = p.getString("dernier_tailscale", null);
        if (tunnel != null && !tunnel.isEmpty()
                && sonde(ctx, tunnel, "F")) return;
        if (ts != null && !ts.isEmpty()
                && sonde(ctx, "http://" + ts + ":8888", "G")) return;
    }

    /** Verifie /ver ; si version superieure : download + install (MajAuto). */
    static boolean sonde(Context ctx, String racine, String canal) {
        try {
            java.net.URL u = new java.net.URL(racine + "/ver");
            java.net.HttpURLConnection c = (java.net.HttpURLConnection)
                    u.openConnection();
            c.setConnectTimeout(6000);
            c.setReadTimeout(8000);
            if (c.getResponseCode() != 200) return false;
            StringBuilder sb = new StringBuilder();
            try (java.io.BufferedReader br = new java.io.BufferedReader(
                    new java.io.InputStreamReader(c.getInputStream()))) {
                String l;
                while ((l = br.readLine()) != null) sb.append(l);
            }
            org.json.JSONObject rep = new org.json.JSONObject(sb.toString());
            int vcDistant = rep.optInt("vc", 0);
            int vcLocal = ctx.getPackageManager().getPackageInfo(
                    ctx.getPackageName(), 0).versionCode;
            if (vcDistant <= vcLocal) return false;
            new Thread(new MajAuto(ctx, racine + "/apk"),
                    "pull-" + canal).start();
            android.util.Log.i(MediaService.TAG, "MAJ par " + canal
                    + " (data 4G/5G) : " + vcLocal + " -> " + vcDistant);
            return true;
        } catch (Exception e) {
            return false;
        }
    }
}
