package ru.zerno.club;

import android.app.Activity;
import android.os.Bundle;
import android.webkit.*;
import android.widget.*;
import android.view.View;

public class Main extends Activity {
    private WebView web;
    private FrameLayout frame;
    private String address;

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        // В эмуляторе это адрес компьютера. На телефоне используется adb reverse.
        boolean emulator = android.os.Build.MODEL.contains("sdk_gphone")
                || android.os.Build.HARDWARE.contains("ranchu");
        address = emulator ? "http://10.0.2.2:8787/" : "http://127.0.0.1:8787/";
        frame = new FrameLayout(this);
        frame.setBackgroundColor(0xFFFAF8F2);
        getWindow().getDecorView().setSystemUiVisibility(
                View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR | View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR);
        frame.setOnApplyWindowInsetsListener((v, w) -> {
            v.setPadding(w.getSystemWindowInsetLeft(), w.getSystemWindowInsetTop(),
                    w.getSystemWindowInsetRight(), w.getSystemWindowInsetBottom());
            return w;
        });
        setContentView(frame);
        web = new WebView(this);
        web.getSettings().setJavaScriptEnabled(true);
        web.getSettings().setDomStorageEnabled(true);
        web.getSettings().setAllowFileAccess(false);
        web.getSettings().setAllowContentAccess(false);
        web.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView w, WebResourceRequest r) {
                return !r.getUrl().toString().startsWith(address);
            }
            @Override public void onReceivedError(WebView w, WebResourceRequest req, WebResourceError e) {
                if (req.isForMainFrame()) runOnUiThread(() -> offline());
            }
        });
        connect();
    }

    private void connect() {
        frame.removeAllViews();
        frame.addView(web);
        web.loadUrl(address);
    }

    private void offline() {
        frame.removeAllViews();
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setGravity(android.view.Gravity.CENTER);
        box.setPadding(64, 64, 64, 64);
        TextView label = new TextView(this);
        label.setTextSize(20);
        label.setText("Зерно • Нет связи с кофейней\n\nЗапустите Start.cmd на компьютере. Для телефона подключите USB и выполните Connect.cmd.\n");
        box.addView(label);
        Button retry = new Button(this);
        retry.setText("Повторить");
        retry.setOnClickListener(v -> connect());
        box.addView(retry);
        frame.addView(box);
    }

    @Override public void onBackPressed() {
        web.evaluateJavascript("window.backPage ? backPage() : false", result -> {
            if (!"true".equals(result)) moveTaskToBack(true);
        });
    }

    @Override protected void onDestroy() {
        frame.removeAllViews();
        web.destroy();
        super.onDestroy();
    }
}