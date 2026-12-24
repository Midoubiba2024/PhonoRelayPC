package fr.perso.phonerelay;

import android.Manifest;
import android.content.Context;
import android.content.pm.PackageManager;
import android.location.Location;
import android.location.LocationListener;
import android.location.LocationManager;
import android.os.Build;
import android.os.Looper;
import android.util.Log;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.BufferedWriter;
import java.io.File;
import java.io.FileReader;
import java.io.FileWriter;
import java.io.InputStreamReader;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;

/**
 * GPS : position en direct (dernier fix) + TRAÇAGE minute par minute
 * conservé 30 JOURS dans un fichier local (jsonl), purge auto.
 * Endpoint /gps = position fraiche ; /trail?jours=30 = polyline.
 */
class GpsTracker {
    private static final String FICHIER = "trajet.jsonl";
    private static final long RETENTION_MS = 30L * 24 * 3600 * 1000;
    private static final long INTERVALLE_ECHANTILLON = 60_000; // 1 minute

    private final Context ctx;
    private LocationManager lm;
    private LocationListener ecouteur;
    private long dernierEnregistre = 0;

    GpsTracker(Context c) {
        ctx = c.getApplicationContext();
    }

    boolean permissionsOK() {
        return ctx.checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION)
                == PackageManager.PERMISSION_GRANTED
            || ctx.checkSelfPermission(Manifest.permission.ACCESS_COARSE_LOCATION)
                == PackageManager.PERMISSION_GRANTED;
    }

    /** Demarrage : ecoute continue (GPS+reseau) + boucle d'echantillonage 1 min. */
    void demarrer() {
        if (!permissionsOK()) {
            Log.w(MediaService.TAG, "GPS : permission localisation absente");
            return;
        }
        lm = (LocationManager) ctx.getSystemService(Context.LOCATION_SERVICE);
        if (lm == null) return;
        ecouteur = new LocationListener() {
            @Override public void onLocationChanged(Location l) { echantillonner(l); }
            @Override public void onProviderDisabled(String p) {}
            @Override public void onProviderEnabled(String p) {}
            @Deprecated public void onStatusChanged(String p, int st, android.os.Bundle ex) {}
        };
        try {
            // fix rapide reseau + gps
            if (lm.isProviderEnabled(LocationManager.NETWORK_PROVIDER))
                lm.requestLocationUpdates(LocationManager.NETWORK_PROVIDER,
                        30_000, 15f, ecouteur, Looper.getMainLooper());
            if (lm.isProviderEnabled(LocationManager.GPS_PROVIDER))
                lm.requestLocationUpdates(LocationManager.GPS_PROVIDER,
                        30_000, 15f, ecouteur, Looper.getMainLooper());
            Log.i(MediaService.TAG, "GPS : tracing demarre (1 point/minute)");
        } catch (Exception e) {
            Log.e(MediaService.TAG, "gps demarrage: " + e);
        }
    }

    void arreter() {
        try { if (lm != null && ecouteur != null) lm.removeUpdates(ecouteur); }
        catch (Exception ignored) {}
    }

    /** Enregistre si > 55 s depuis le dernier point (rythme 1/min). */
    private synchronized void echantillonner(Location l) {
        if (l == null) return;
        long maintenant = System.currentTimeMillis();
        if (maintenant - dernierEnregistre < 55_000) return;
        dernierEnregistre = maintenant;
        try {
            JSONObject o = new JSONObject();
            o.put("t", maintenant);
            o.put("lat", l.getLatitude());
            o.put("lon", l.getLongitude());
            o.put("alt", Math.round(l.getAltitude()));
            o.put("vit", Math.round(l.getSpeed() * 3.6));  // km/h
            o.put("prec", Math.round(l.getAccuracy()));
            BufferedWriter bw = new BufferedWriter(new FileWriter(fichier(), true));
            bw.write(o.toString());
            bw.newLine();
            bw.close();
            purger();
        } catch (Exception e) {
            Log.w(MediaService.TAG, "gps enregistrement: " + e);
        }
    }

    private File fichier() { return new File(ctx.getFilesDir(), FICHIER); }

    /** Purge des points de plus de 30 jours. */
    private void purger() {
        File f = fichier();
        if (!f.exists()) return;
        long limite = System.currentTimeMillis() - RETENTION_MS;
        File tmp = new File(ctx.getFilesDir(), FICHIER + ".tmp");
        try (BufferedReader br = new BufferedReader(new FileReader(f));
             BufferedWriter bw = new BufferedWriter(new FileWriter(tmp))) {
            String ligne;
            int gardes = 0;
            while ((ligne = br.readLine()) != null) {
                int i = ligne.indexOf("\"t\":");
                if (i < 0) continue;
                long t = Long.parseLong(ligne.substring(i + 4).replaceAll("[^0-9].*", ""));
                if (t >= limite) { bw.write(ligne); bw.newLine(); gardes++; }
            }
            br.close(); bw.close();
            if (gardes > 0) f.renameTo(new File(ctx.getFilesDir(), FICHIER + ".bak"));
            tmp.renameTo(f);
        } catch (Exception ignored) {}
    }

    /** Position fraiche — dernier fix connu (0,3 s grace aux updates continues). */
    JSONObject positionActuelle() {
        try {
            Location l = null;
            for (String prov : new String[]{LocationManager.GPS_PROVIDER,
                    LocationManager.NETWORK_PROVIDER}) {
                if (lm != null && lm.isProviderEnabled(prov)
                        && permissionsOK()) {
                    l = lm.getLastKnownLocation(prov);
                    if (l != null) break;
                }
            }
            JSONObject o = new JSONObject();
            if (l != null) {
                o.put("lat", l.getLatitude());
                o.put("lon", l.getLongitude());
                o.put("vit", Math.round(l.getSpeed() * 3.6));
                o.put("prec", Math.round(l.getAccuracy()));
                o.put("t", l.getTime());
            } else {
                o.put("erreur", "ACQUISITION_SATELLITE_EN_COURS");
                o.put("conseil", "Localisez-vous pres d'une fenetre/exterieur "
                        + "30-90 s : le premier fix arrive (les suivants sont "
                        + "instantanes). Permissions : OK.");
            }
            return o;
        } catch (Exception e) {
            JSONObject o = new JSONObject();
            try { o.put("erreur", String.valueOf(e)); } catch (Exception ignored) {}
            return o;
        }
    }

    /** Trajet des N derniers jours (compact : [[t,lat,lon,vit], ...]). */
    JSONArray trail(int jours) {
        JSONArray poly = new JSONArray();
        long limite = System.currentTimeMillis() - jours * 24_3600_1000L;
        try (BufferedReader br = new BufferedReader(
                new InputStreamReader(ctx.openFileInput(FICHIER)))) {
            String ligne;
            while ((ligne = br.readLine()) != null) {
                int i = ligne.indexOf("\"t\":");
                if (i < 0) continue;
                long t = Long.parseLong(ligne.substring(i + 4).replaceAll("[^0-9].*", ""));
                if (t < limite) continue;
                JSONObject o = new JSONObject(ligne);
                JSONArray pt = new JSONArray();
                pt.put(o.optLong("t"));
                pt.put(o.optDouble("lat"));
                pt.put(o.optDouble("lon"));
                pt.put(o.optInt("vit", 0));
                poly.put(pt);
            }
        } catch (Exception ignored) {}
        return poly;
    }
}
