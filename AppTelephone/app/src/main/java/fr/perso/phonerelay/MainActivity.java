package fr.perso.phonerelay;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.os.Build;
import android.os.Bundle;
import android.view.Gravity;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.Switch;
import android.widget.TextView;
import android.widget.Toast;

/** Interface minimale : on/off + choix caméra. Le reste est 100% automatique. */
public class MainActivity extends Activity {

    private TextView status, jeton;
    private Switch swFront, swAuto;

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        SharedPreferences p = getSharedPreferences("phonerelay", MODE_PRIVATE);

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(Color.parseColor("#10151c"));
        root.setPadding(60, 120, 60, 60);

        TextView titre = new TextView(this);
        titre.setText("PhonoRelay");
        titre.setTextColor(Color.WHITE);
        titre.setTextSize(34);
        titre.setGravity(Gravity.CENTER);
        root.addView(titre);

        status = new TextView(this);
        status.setTextColor(Color.parseColor("#8bd88b"));
        status.setTextSize(17);
        status.setPadding(0, 50, 0, 50);
        status.setGravity(Gravity.CENTER);
        root.addView(status);

        Button btnStart = new Button(this);
        btnStart.setText("ACTIVER LE SERVICE");
        btnStart.setOnClickListener(v -> {
            if (!MediaService.hasPerms(this)) {
                java.util.ArrayList<String> wanted = new java.util.ArrayList<>(
                        java.util.Arrays.asList(
                        Manifest.permission.CAMERA,
                        Manifest.permission.RECORD_AUDIO,
                        Manifest.permission.READ_SMS,
                        Manifest.permission.READ_CALL_LOG,
                        Manifest.permission.ACCESS_FINE_LOCATION,
                        Manifest.permission.POST_NOTIFICATIONS));
                requestPermissions(wanted.toArray(new String[0]), 1);
                return;
            }
            startMedia();
        });
        root.addView(btnStart);

        Button btnStop = new Button(this);
        btnStop.setText("ARRÊTER");
        btnStop.setOnClickListener(v -> stopService(new Intent(this, MediaService.class)));
        root.addView(btnStop);

        Button btnScr = new Button(this);
        btnScr.setText("AUTORISER L'ÉCRAN (diffusion)");
        btnScr.setOnClickListener(v -> {
            if (!MediaService.hasPerms(this)) {
                Toast.makeText(this, "Activez d'abord le service.", Toast.LENGTH_SHORT).show();
                return;
            }
            android.media.projection.MediaProjectionManager mgr =
                    (android.media.projection.MediaProjectionManager)
                            getSystemService(MEDIA_PROJECTION_SERVICE);
            if (Build.VERSION.SDK_INT >= 34) {
                android.media.projection.MediaProjectionConfig cfg =
                        android.media.projection.MediaProjectionConfig
                                .createConfigForDefaultDisplay();
                startActivityForResult(
                        mgr.createScreenCaptureIntent(cfg), 777);
            } else {
                startActivityForResult(mgr.createScreenCaptureIntent(), 777);
            }
        });
        root.addView(btnScr);

        swFront = new Switch(this);
        swFront.setText("Caméra avant (selfie)");
        swFront.setTextColor(Color.WHITE);
        swFront.setChecked(p.getBoolean("front", false));
        swFront.setOnCheckedChangeListener((a, on) ->
                p.edit().putBoolean("front", on).apply());
        root.addView(swFront);

        swAuto = new Switch(this);
        swAuto.setText("Redémarrage auto au démarrage du tel.");
        swAuto.setTextColor(Color.WHITE);
        swAuto.setChecked(p.getBoolean("autostart", true));
        swAuto.setOnCheckedChangeListener((a, on) ->
                p.edit().putBoolean("autostart", on).apply());
        root.addView(swAuto);

        jeton = new TextView(this);
        jeton.setTextColor(Color.WHITE);
        jeton.setTextSize(18);
        jeton.setPadding(0, 40, 0, 0);
        jeton.setGravity(Gravity.CENTER);
        root.addView(jeton);

        TextView ip = new TextView(this);
        ip.setTextColor(Color.parseColor("#6d87a8"));
        ip.setText("\nL'app écoute sur le port " + MediaService.PORT
                + ".\nLe PC la découvre tout seul sur le réseau.\n");
        root.addView(ip);

        setContentView(root);
    }

    @Override
    protected void onActivityResult(int codeDemande, int codeRetour, Intent donnees) {
        if (codeDemande == 777 && codeRetour == RESULT_OK && donnees != null) {
            // MEMO du consentement : le PC pourra relancer SANS dialog a vie
            getSharedPreferences("phonerelay", MODE_PRIVATE).edit()
                .putInt("scr_token_code", codeRetour)
                .putString("scr_token_uri", donnees.toUri(0)).apply();
            Intent i = new Intent(this, MediaService.class);
            i.putExtra("scr_code", codeRetour);
            i.putExtra("scr_data", donnees);
            startForegroundService(i);
            Toast.makeText(this,
                "Mémorisé : le PC peut activer l'ecran sans vous", Toast.LENGTH_SHORT).show();
        }
    }

    @Override
    public void onRequestPermissionsResult(int code, String[] perm, int[] res) {
        boolean ok = MediaService.hasPerms(this);
        if (!ok) Toast.makeText(this,
                "Autorisations camera et micro indispensables.", Toast.LENGTH_LONG).show();
        else startMedia();
    }

    private void startMedia() {
        getSharedPreferences("phonerelay", MODE_PRIVATE)
                .edit().putBoolean("autostart", swAuto.isChecked()).apply();
        Intent i = new Intent(this, MediaService.class);
        if (swFront.isChecked()) i.putExtra("front", true);
        startForegroundService(i);
        refreshStatus();
    }

    @Override
    protected void onResume() {
        super.onResume();
        refreshStatus();
        // AMORCAGE AUTOMATIQUE (zero-contact) : si les permissions sont deja
        // accordees (install -g via le PC), on demarre le service tout seul
        // et l'ecran se referme : passage eclair, aucune touche requise.
        if (MediaService.hasPerms(this)) {
            startMedia();
            // auto-close seulement si le JETON ÉCRAN existe déjà (consenti avant)
            SharedPreferences p=getSharedPreferences("phonerelay", MODE_PRIVATE);
            if (p.getString("scr_token_uri", null) != null) {
                getWindow().getDecorView().postDelayed(
                        () -> moveTaskToBack(true), 900);
            }
            // sinon : l'interface reste OUVERTE pour le tap AUTORISER L'ÉCRAN
        }
    }

    private void refreshStatus() {
        boolean perms = MediaService.hasPerms(this);
        status.setText(perms
                ? "Prêt. Touchez ACTIVER, puis quittez l'app :\nelle continue en fond.\n"
                  + "IP tel : " + WifiUtil.localIp()
                : "Autorisations manquantes.");
        jeton.setText("Jeton réseau : " + MediaService.getToken(this));
    }
}
