package com.clicker.app;

import android.app.Activity;
import android.Manifest;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.database.Cursor;
import android.provider.CallLog;
import android.provider.ContactsContract;
import android.content.SharedPreferences;
import android.content.pm.ResolveInfo;
import android.graphics.Color;
import android.os.BatteryManager;
import android.os.Build;
import android.os.Environment;
import android.os.StatFs;
import android.graphics.PixelFormat;
import android.net.Uri;
import android.net.http.SslError;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.speech.RecognitionListener;
import android.speech.RecognizerIntent;
import android.speech.SpeechRecognizer;
import android.speech.tts.TextToSpeech;
import android.speech.tts.UtteranceProgressListener;
import android.speech.tts.Voice;
import android.view.Gravity;
import android.view.View;
import android.view.Window;
import android.view.WindowManager;
import android.webkit.JavascriptInterface;
import android.webkit.SslErrorHandler;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URI;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;

/**
 * Clicker for Android: it works on the phone by itself (phone chat, phone actions and
 * speech), and it can also connect to your PC's Clicker page on the same Wi-Fi.
 * Connected mode shares memory, history, personas, voices and colors with the PC.
 */
public class MainActivity extends Activity {
    private static final int REQ_LISTEN = 77;
    private static final int REQ_CALL = 89;
    private static final int REQ_CONTACTS = 90;

    private WebView web;
    private TextToSpeech tts;
    private volatile boolean ttsReady = false;
    private volatile boolean ttsFailed = false;
    private volatile String currentUtteranceId = null;
    private boolean listening = false;
    private SpeechRecognizer liveRecognizer = null;
    private boolean liveListening = false;
    private String livePartialText = "";
    private String pendingCallNumber = "";
    private String pendingCallTarget = "";
    private String pendingSpeak = null;
    private volatile String chosenTtsVoice = "";
    private WindowManager overlayWindow;
    private LinearLayout overlayRoot;
    private LinearLayout overlayPanel;
    private TextView overlayStatus;
    private LinearLayout overlayContent;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        requestWindowFeature(Window.FEATURE_NO_TITLE);
        web = new WebView(this);
        web.setBackgroundColor(Color.parseColor("#04121f"));
        WebSettings settings = web.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setMediaPlaybackRequiresUserGesture(false);
        web.addJavascriptInterface(this, "ClickerAndroid");
        web.setWebViewClient(new WebViewClient() {
            @Override
            public void onReceivedSslError(WebView view, SslErrorHandler handler, SslError error) {
                // The PC uses a self-signed certificate on your own Wi-Fi network.
                if (error != null && isLocalUrl(error.getUrl())) {
                    handler.proceed();
                } else {
                    handler.cancel();
                }
            }

            @Override
            public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
                // If the saved PC link cannot be reached, keep working on the phone alone.
                if (request != null && request.isForMainFrame()) {
                    String failed = request.getUrl() == null ? "" : request.getUrl().toString();
                    if (failed.startsWith("http://") || failed.startsWith("https://")) {
                        view.loadUrl("file:///android_asset/standalone.html?offline=1");
                    }
                }
            }
        });
        setContentView(web);

        tts = new TextToSpeech(this, new TextToSpeech.OnInitListener() {
            @Override
            public void onInit(int status) {
                if (status != TextToSpeech.SUCCESS) {
                    ttsFailed = true;
                    pendingSpeak = null;
                    speakFinished();
                    return;
                }
                ttsReady = true;
                int result = tts.setLanguage(Locale.UK);
                if (result == TextToSpeech.LANG_MISSING_DATA || result == TextToSpeech.LANG_NOT_SUPPORTED) {
                    tts.setLanguage(Locale.US);
                }
                tts.setSpeechRate(0.95f);
                tts.setOnUtteranceProgressListener(new UtteranceProgressListener() {
                    @Override
                    public void onStart(String id) {
                    }

                    @Override
                    public void onDone(String id) {
                        speakFinishedFor(id);
                    }

                    @Override
                    public void onError(String id) {
                        speakFinishedFor(id);
                    }

                    @Override
                    public void onStop(String id, boolean interrupted) {
                        speakFinishedFor(id);
                    }
                });
                String waiting = pendingSpeak;
                pendingSpeak = null;
                if (waiting != null) {
                    doSpeak(waiting);
                }
            }
        });

        String url = prefs().getString("server", "");
        if (url.isEmpty()) {
            web.loadUrl("file:///android_asset/setup.html");
        } else {
            web.loadUrl(url);
        }
    }

    private static boolean isLocalUrl(String url) {
        try {
            String host = new URI(url).getHost();
            if (host == null) {
                return false;
            }
            host = host.toLowerCase(Locale.US);
            if (host.equals("localhost") || host.endsWith(".local")) {
                return true;
            }
            String[] parts = host.split("\\.");
            if (parts.length != 4) {
                return false;
            }
            int first = Integer.parseInt(parts[0]);
            int second = Integer.parseInt(parts[1]);
            for (int i = 0; i < 4; i++) {
                int part = Integer.parseInt(parts[i]);
                if (part < 0 || part > 255) {
                    return false;
                }
            }
            return first == 10 || first == 127
                    || (first == 192 && second == 168)
                    || (first == 172 && second >= 16 && second <= 31);
        } catch (Exception ignored) {
            return false;
        }
    }

    private SharedPreferences prefs() {
        return getSharedPreferences("clicker", Context.MODE_PRIVATE);
    }

    private void speakFinished() {
        runOnUiThread(new Runnable() {
            @Override
            public void run() {
                try {
                    web.evaluateJavascript("window.clickerSpokeDone && window.clickerSpokeDone()", null);
                } catch (Exception ignored) {
                }
            }
        });
    }

    private void speakFinishedFor(String id) {
        if (id != null && id.equals(currentUtteranceId)) {
            currentUtteranceId = null;
            speakFinished();
        }
    }

    private void jsCall(final String script) {
        runOnUiThread(new Runnable() {
            @Override
            public void run() {
                try {
                    web.evaluateJavascript(script, null);
                } catch (Exception ignored) {
                }
            }
        });
    }

    private void doSpeak(String text) {
        String id = "c" + System.nanoTime();
        currentUtteranceId = null;
        tts.stop();
        currentUtteranceId = id;
        String wanted = chosenTtsVoice;
        if (wanted != null && !wanted.isEmpty()) {
            try {
                Set<Voice> voices = tts.getVoices();
                if (voices != null) {
                    for (Voice voice : voices) {
                        if (voice.getName().equals(wanted)) {
                            tts.setVoice(voice);
                            break;
                        }
                    }
                }
            } catch (Exception ignored) {
            }
        }
        int result = tts.speak(text, TextToSpeech.QUEUE_FLUSH, null, id);
        if (result == TextToSpeech.ERROR) {
            speakFinishedFor(id);
        }
    }

    @JavascriptInterface
    public void speak(final String text) {
        runOnUiThread(new Runnable() {
            @Override
            public void run() {
                if (text == null || text.trim().isEmpty()) {
                    pendingSpeak = null;
                    speakFinished();
                    return;
                }
                if (!ttsReady) {
                    if (ttsFailed) {
                        speakFinished();
                    } else {
                        pendingSpeak = text;
                    }
                    return;
                }
                doSpeak(text);
            }
        });
    }

    @JavascriptInterface
    public String listDeviceVoices() {
        try {
            JSONArray arr = new JSONArray();
            if (tts != null) {
                Set<Voice> voices = tts.getVoices();
                if (voices != null) {
                    for (Voice voice : voices) {
                        JSONObject item = new JSONObject();
                        item.put("name", voice.getName());
                        item.put("locale", voice.getLocale() == null ? "" : voice.getLocale().toString());
                        arr.put(item);
                    }
                }
            }
            return arr.toString();
        } catch (Exception exc) {
            return "[]";
        }
    }

    @JavascriptInterface
    public void speakWithVoice(final String text, final String voiceName) {
        chosenTtsVoice = voiceName == null ? "" : voiceName.trim();
        speak(text);
    }

    @JavascriptInterface
    public void stopSpeak() {
        runOnUiThread(new Runnable() {
            @Override
            public void run() {
                pendingSpeak = null;
                currentUtteranceId = null;
                if (ttsReady) {
                    tts.stop();
                }
                try {
                    web.evaluateJavascript("window.clickerSpokeDone && window.clickerSpokeDone()", null);
                } catch (Exception ignored) {
                }
            }
        });
    }

    @JavascriptInterface
    public void listen() {
        runOnUiThread(new Runnable() {
            @Override
            public void run() {
                if (listening) {
                    jsCall("window.clickerListenStopped && window.clickerListenStopped()");
                    return;
                }
                try {
                    Intent intent = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
                    intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
                    intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE, "en-GB");
                    intent.putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1);
                    listening = true;
                    startActivityForResult(intent, REQ_LISTEN);
                } catch (Exception exc) {
                    listening = false;
                    jsCall("window.clickerListenError && window.clickerListenError("
                            + JSONObject.quote("Speech recognition is not available on this phone. Type your message instead.") + ")");
                }
            }
        });
    }

    @JavascriptInterface
    public void stopListen() {
        runOnUiThread(new Runnable() {
            @Override
            public void run() {
                if (listening) {
                    listening = false;
                    try {
                        finishActivity(REQ_LISTEN);
                    } catch (Exception ignored) {
                    }
                }
                try {
                    web.evaluateJavascript("window.clickerListenStopped && window.clickerListenStopped()", null);
                } catch (Exception ignored) {
                }
            }
        });
    }

    /** Live microphone listening without leaving the page, so the user can talk over Jarvis. */
    @JavascriptInterface
    public void listenLive() {
        runOnUiThread(new Runnable() {
            @Override
            public void run() {
                startLiveListening();
            }
        });
    }

    private void startLiveListening() {
        try {
            if (liveRecognizer != null) {
                try { liveRecognizer.cancel(); } catch (Exception ignored) {}
                try { liveRecognizer.destroy(); } catch (Exception ignored) {}
                liveRecognizer = null;
            }
            if (!SpeechRecognizer.isRecognitionAvailable(MainActivity.this)) {
                liveListening = false;
                jsCall("window.clickerLiveStopped && window.clickerLiveStopped()");
                return;
            }
            liveRecognizer = SpeechRecognizer.createSpeechRecognizer(MainActivity.this);
            liveListening = true;
            livePartialText = "";
            liveRecognizer.setRecognitionListener(new RecognitionListener() {
                @Override
                public void onReadyForSpeech(Bundle params) {
                }

                @Override
                public void onBeginningOfSpeech() {
                }

                @Override
                public void onRmsChanged(float rmsdB) {
                }

                @Override
                public void onBufferReceived(byte[] buffer) {
                }

                @Override
                public void onEndOfSpeech() {
                }

                @Override
                public void onError(int error) {
                    liveListening = false;
                    String text = livePartialText == null ? "" : livePartialText.trim();
                    livePartialText = "";
                    if (!text.isEmpty()) {
                        jsCall("window.clickerLiveHeard && window.clickerLiveHeard(" + JSONObject.quote(text) + ")");
                    } else {
                        jsCall("window.clickerLiveStopped && window.clickerLiveStopped()");
                    }
                }

                @Override
                public void onResults(Bundle results) {
                    liveListening = false;
                    ArrayList<String> list = results == null ? null : results.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
                    String text = list != null && !list.isEmpty() && list.get(0) != null ? list.get(0) : livePartialText;
                    livePartialText = "";
                    if (text != null && !text.trim().isEmpty()) {
                        jsCall("window.clickerLiveHeard && window.clickerLiveHeard(" + JSONObject.quote(text.trim()) + ")");
                    } else {
                        jsCall("window.clickerLiveStopped && window.clickerLiveStopped()");
                    }
                }

                @Override
                public void onPartialResults(Bundle partialResults) {
                    ArrayList<String> list = partialResults == null ? null : partialResults.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
                    if (list != null && !list.isEmpty() && list.get(0) != null) {
                        livePartialText = list.get(0);
                        jsCall("window.clickerLivePartial && window.clickerLivePartial(" + JSONObject.quote(livePartialText) + ")");
                    }
                }

                @Override
                public void onEvent(int eventType, Bundle params) {
                }
            });
            Intent intent = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
            intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
            intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE, "en-GB");
            intent.putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true);
            intent.putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1);
            liveRecognizer.startListening(intent);
        } catch (Exception exc) {
            liveListening = false;
            jsCall("window.clickerLiveStopped && window.clickerLiveStopped()");
        }
    }

    @JavascriptInterface
    public void stopLiveListen() {
        runOnUiThread(new Runnable() {
            @Override
            public void run() {
                liveListening = false;
                livePartialText = "";
                if (liveRecognizer != null) {
                    try { liveRecognizer.cancel(); } catch (Exception ignored) {}
                    try { liveRecognizer.destroy(); } catch (Exception ignored) {}
                    liveRecognizer = null;
                }
            }
        });
    }

    @JavascriptInterface
    public String getMyNumber() {
        String value = prefs().getString("my_number", "");
        return value == null ? "" : value;
    }

    @JavascriptInterface
    public String setMyNumber(final String number) {
        String value = number == null ? "" : number.trim();
        prefs().edit().putString("my_number", value).apply();
        return value.isEmpty() ? "My phone number was cleared." : "Saved your phone number: " + value;
    }

    private void openDialer(String number) {
        try {
            Intent dial = new Intent(Intent.ACTION_DIAL, Uri.parse("tel:" + Uri.encode(number)));
            dial.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            startActivity(dial);
        } catch (Exception ignored) {
            Toast.makeText(MainActivity.this, "Open your Phone app and dial " + number + ".", Toast.LENGTH_LONG).show();
        }
    }

    private String placeCall(String number) {
        try {
            Intent call = new Intent(Intent.ACTION_CALL, Uri.parse("tel:" + Uri.encode(number)));
            call.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            startActivity(call);
            return "Calling " + number + " now. The phone app is open on the call.";
        } catch (Exception exc) {
            openDialer(number);
            return "Android did not let Clicker place the call. The dialer is open with " + number + "; tap Call.";
        }
    }

    private String resolvePhoneNumber(String target) {
        String digits = target.replaceAll("[^0-9+]", "");
        if (digits.length() >= 3 && target.matches(".*\\d.*")) {
            return digits;
        }
        if (checkSelfPermission(Manifest.permission.READ_CONTACTS) != PackageManager.PERMISSION_GRANTED) {
            return null;
        }
        Cursor cursor = null;
        try {
            Uri uri = Uri.withAppendedPath(ContactsContract.CommonDataKinds.Phone.CONTENT_FILTER_URI, Uri.encode(target));
            cursor = getContentResolver().query(uri,
                    new String[]{ContactsContract.CommonDataKinds.Phone.NUMBER, ContactsContract.CommonDataKinds.Phone.DISPLAY_NAME},
                    null, null, null);
            if (cursor != null && cursor.moveToFirst()) {
                String found = cursor.getString(0);
                if (found != null && !found.trim().isEmpty()) {
                    return found.trim();
                }
            }
        } catch (Exception ignored) {
        } finally {
            if (cursor != null) cursor.close();
        }
        return null;
    }

    @JavascriptInterface
    public String callNumber(final String rawTarget) {
        String target = rawTarget == null ? "" : rawTarget.trim();
        if (target.isEmpty()) {
            return "Say who to call, a contact name or a phone number.";
        }
        String lower = target.toLowerCase(Locale.US);
        if (lower.equals("me") || lower.equals("myself") || lower.equals("my phone") || lower.equals("my number")) {
            String mine = getMyNumber().trim();
            if (mine.isEmpty()) {
                return "No saved number for you yet. Open Phone, save My phone number, or say call followed by a number or contact name.";
            }
            target = mine;
        }
        if (target.toLowerCase(Locale.US).equals("jarvis") || target.toLowerCase(Locale.US).equals("clicker")) {
            return "Use the Call Jarvis button to start a free voice call inside Clicker.";
        }
        final String number = resolvePhoneNumber(target);
        if (number == null) {
            if (checkSelfPermission(Manifest.permission.READ_CONTACTS) != PackageManager.PERMISSION_GRANTED) {
                pendingCallTarget = target;
                runOnUiThread(new Runnable() {
                    @Override
                    public void run() {
                        requestPermissions(new String[]{Manifest.permission.READ_CONTACTS}, REQ_CONTACTS);
                    }
                });
                return "Android needs Contacts permission to find " + target + ". Tap Allow, and Jarvis calls the contact. Or say the phone number instead.";
            }
            return "I could not find a contact named " + target + ". Say the phone number instead.";
        }
        if (checkSelfPermission(Manifest.permission.CALL_PHONE) != PackageManager.PERMISSION_GRANTED) {
            pendingCallNumber = number;
            runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    requestPermissions(new String[]{Manifest.permission.CALL_PHONE}, REQ_CALL);
                }
            });
            return "Android needs Phone permission to place the call to " + number + ". Tap Allow, and the call starts. If you tap Deny, the dialer opens.";
        }
        return placeCall(number);
    }

    @JavascriptInterface
    public void connect(final String url) {
        runOnUiThread(new Runnable() {
            @Override
            public void run() {
                String link = url == null ? "" : url.trim();
                if (link.isEmpty()) {
                    Toast.makeText(MainActivity.this, "Paste your Clicker link first.", Toast.LENGTH_SHORT).show();
                    return;
                }
                if (!link.startsWith("http://") && !link.startsWith("https://")) {
                    link = "https://" + link;
                }
                prefs().edit().putString("server", link).apply();
                web.loadUrl(link);
            }
        });
    }

    @JavascriptInterface
    public void changeServer() {
        runOnUiThread(new Runnable() {
            @Override
            public void run() {
                prefs().edit().remove("server").apply();
                web.loadUrl("file:///android_asset/setup.html");
            }
        });
    }

    @JavascriptInterface
    public String getServer() {
        return prefs().getString("server", "");
    }

    @JavascriptInterface
    public void openStandalone() {
        runOnUiThread(new Runnable() {
            @Override
            public void run() {
                web.loadUrl("file:///android_asset/standalone.html");
            }
        });
    }

    @JavascriptInterface
    public void openSetup() {
        runOnUiThread(new Runnable() {
            @Override
            public void run() {
                web.loadUrl("file:///android_asset/setup.html");
            }
        });
    }

    @JavascriptInterface
    public void connectSaved() {
        runOnUiThread(new Runnable() {
            @Override
            public void run() {
                String saved = prefs().getString("server", "");
                if (saved == null || saved.trim().isEmpty()) {
                    web.loadUrl("file:///android_asset/setup.html");
                } else {
                    web.loadUrl(saved);
                }
            }
        });
    }

    @JavascriptInterface
    public void openUrl(final String urlText) {
        final String link = urlText == null ? "" : urlText.trim();
        if (link.isEmpty()) {
            return;
        }
        runOnUiThread(new Runnable() {
            @Override
            public void run() {
                try {
                    startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(link)));
                } catch (Exception exc) {
                    Toast.makeText(MainActivity.this, "Could not open the link in a browser.", Toast.LENGTH_SHORT).show();
                }
            }
        });
    }

    @JavascriptInterface
    public String getPhoneConfig() {
        return prefs().getString("phone_ai", "{}");
    }

    @JavascriptInterface
    public void savePhoneConfig(final String json) {
        prefs().edit().putString("phone_ai", json == null || json.trim().isEmpty() ? "{}" : json).apply();
    }

    @JavascriptInterface
    public void aiPost(final String urlText, final String key, final String payloadJson, final String requestId) {
        final String id = requestId == null ? "" : requestId;
        new Thread(new Runnable() {
            @Override
            public void run() {
                String result = doAiPost(urlText, key, payloadJson);
                jsCall("window.clickerAiReply && window.clickerAiReply("
                        + JSONObject.quote(id) + "," + JSONObject.quote(result) + ")");
            }
        }).start();
    }

    private static String readAll(InputStream stream) {
        if (stream == null) {
            return "";
        }
        StringBuilder sb = new StringBuilder();
        try (BufferedReader reader = new BufferedReader(new InputStreamReader(stream, StandardCharsets.UTF_8))) {
            String line;
            while ((line = reader.readLine()) != null) {
                sb.append(line).append('\n');
            }
        } catch (Exception ignored) {
        }
        return sb.toString();
    }

    private static String friendlyAiError(int code, String body) {
        String snippet = body == null ? "" : body.replaceAll("\\s+", " ").trim();
        if (snippet.length() > 220) {
            snippet = snippet.substring(0, 220);
        }
        if (code == 401 || code == 403) {
            return "The AI service refused the API key (error " + code
                    + "). Check your key and provider in Phone AI settings.";
        }
        if (code == 429) {
            return "The AI service is busy or rate-limited right now (error 429). "
                    + "Wait a moment and try again, or switch provider in Phone AI settings.";
        }
        if (code == 404) {
            return "The AI service could not find that model or address (error 404). "
                    + "Check the model and base URL in Phone AI settings.";
        }
        return "The AI service returned error " + code + ": " + snippet;
    }

    private String doAiPost(String urlText, String key, String payloadJson) {
        HttpURLConnection conn = null;
        try {
            URL url = new URL(urlText == null ? "" : urlText.trim());
            conn = (HttpURLConnection) url.openConnection();
            conn.setRequestMethod("POST");
            conn.setConnectTimeout(20000);
            conn.setReadTimeout(120000);
            conn.setDoOutput(true);
            conn.setRequestProperty("Content-Type", "application/json");
            if (key != null && !key.trim().isEmpty()) {
                conn.setRequestProperty("Authorization", "Bearer " + key.trim());
            }
            byte[] bytes = (payloadJson == null ? "{}" : payloadJson).getBytes(StandardCharsets.UTF_8);
            conn.setFixedLengthStreamingMode(bytes.length);
            OutputStream output = conn.getOutputStream();
            try {
                output.write(bytes);
                output.flush();
            } finally {
                output.close();
            }
            int code = conn.getResponseCode();
            InputStream stream = code >= 200 && code < 300 ? conn.getInputStream() : conn.getErrorStream();
            String body = readAll(stream);
            JSONObject out = new JSONObject();
            if (code >= 200 && code < 300) {
                JSONObject data = new JSONObject(body);
                JSONObject message = data.getJSONArray("choices").getJSONObject(0).getJSONObject("message");
                Object content = message.opt("content");
                out.put("ok", true);
                out.put("text", content == null ? "" : String.valueOf(content).trim());
            } else {
                out.put("ok", false);
                out.put("status", code);
                out.put("error", friendlyAiError(code, body));
            }
            return out.toString();
        } catch (Exception exc) {
            try {
                JSONObject out = new JSONObject();
                out.put("ok", false);
                out.put("error", "Cannot reach the AI service. Check the phone internet connection. ("
                        + String.valueOf(exc.getMessage()) + ")");
                return out.toString();
            } catch (Exception ignored) {
                return "{\"ok\":false,\"error\":\"Cannot reach the AI service.\"}";
            }
        } finally {
            if (conn != null) {
                conn.disconnect();
            }
        }
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    @JavascriptInterface
    public String phoneControlInfo() {
        try {
            JSONObject out = new JSONObject();
            out.put("enabled", ClickerAccessibilityService.isReady());
            out.put("overlay", Settings.canDrawOverlays(this));
            return out.toString();
        } catch (Exception exc) {
            return "{\"enabled\":false,\"overlay\":false}";
        }
    }

    @JavascriptInterface
    public void openPhoneControlSettings() {
        runOnUiThread(new Runnable() {
            @Override
            public void run() {
                try {
                    startActivity(new Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS));
                } catch (Exception exc) {
                    Toast.makeText(MainActivity.this, "Open Android Settings > Accessibility.", Toast.LENGTH_LONG).show();
                }
            }
        });
    }

    @JavascriptInterface
    public void openOverlaySettings() {
        runOnUiThread(new Runnable() {
            @Override
            public void run() {
                try {
                    Intent intent = new Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION,
                            Uri.parse("package:" + getPackageName()));
                    startActivity(intent);
                } catch (Exception exc) {
                    Toast.makeText(MainActivity.this, "Allow Display over other apps for Clicker in Android Settings.", Toast.LENGTH_LONG).show();
                }
            }
        });
    }

    private List<ResolveInfo> launchableApps() {
        Intent intent = new Intent(Intent.ACTION_MAIN, null);
        intent.addCategory(Intent.CATEGORY_LAUNCHER);
        List<ResolveInfo> apps = getPackageManager().queryIntentActivities(intent, 0);
        Collections.sort(apps, new Comparator<ResolveInfo>() {
            @Override
            public int compare(ResolveInfo a, ResolveInfo b) {
                String la = String.valueOf(a.loadLabel(getPackageManager())).toLowerCase(Locale.US);
                String lb = String.valueOf(b.loadLabel(getPackageManager())).toLowerCase(Locale.US);
                return la.compareTo(lb);
            }
        });
        return apps;
    }

    @JavascriptInterface
    public String listApps() {
        JSONArray out = new JSONArray();
        Set<String> seen = new HashSet<String>();
        try {
            for (ResolveInfo ri : launchableApps()) {
                String pkg = ri.activityInfo.packageName;
                if (!seen.add(pkg)) {
                    continue;
                }
                JSONObject item = new JSONObject();
                item.put("package", pkg);
                item.put("name", String.valueOf(ri.loadLabel(getPackageManager())));
                out.put(item);
            }
        } catch (Exception ignored) {
        }
        return out.toString();
    }

    @JavascriptInterface
    public boolean openApp(final String pkg) {
        if (pkg == null || pkg.trim().isEmpty()) {
            return false;
        }
        try {
            final Intent launch = getPackageManager().getLaunchIntentForPackage(pkg.trim());
            if (launch == null) {
                return false;
            }
            launch.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    try {
                        startActivity(launch);
                    } catch (Exception ignored) {
                    }
                }
            });
            return true;
        } catch (Exception exc) {
            return false;
        }
    }

    @JavascriptInterface
    public String showPhoneBubble() {
        if (!Settings.canDrawOverlays(this)) {
            openOverlaySettings();
            return "overlay";
        }
        runOnUiThread(new Runnable() {
            @Override
            public void run() {
                showOverlayBubble();
            }
        });
        return "shown";
    }

    @JavascriptInterface
    public String readScreen() {
        return ClickerAccessibilityService.screenJson();
    }

    @JavascriptInterface
    public boolean tap(double x, double y) {
        return ClickerAccessibilityService.tap(x, y);
    }

    @JavascriptInterface
    public boolean swipe(double x1, double y1, double x2, double y2, long ms) {
        return ClickerAccessibilityService.swipe(x1, y1, x2, y2, ms);
    }

    @JavascriptInterface
    public boolean phoneBack() {
        return ClickerAccessibilityService.back();
    }

    @JavascriptInterface
    public boolean phoneHome() {
        return ClickerAccessibilityService.home();
    }

    @JavascriptInterface
    public boolean phoneRecents() {
        return ClickerAccessibilityService.recents();
    }

    @JavascriptInterface
    public boolean phoneNotifications() {
        return ClickerAccessibilityService.notifications();
    }

    @JavascriptInterface
    public boolean phoneQuickSettings() {
        return ClickerAccessibilityService.quickSettings();
    }

    @JavascriptInterface
    public String phoneStats() {
        try {
            JSONObject out = new JSONObject();
            BatteryManager bm = (BatteryManager) getSystemService(BATTERY_SERVICE);
            int pct = -1;
            if (bm != null) {
                pct = bm.getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY);
            }
            boolean charging = false;
            try {
                Intent battery = registerReceiver(null, new android.content.IntentFilter(Intent.ACTION_BATTERY_CHANGED));
                if (battery != null) {
                    int status = battery.getIntExtra(BatteryManager.EXTRA_STATUS, -1);
                    charging = status == BatteryManager.BATTERY_STATUS_CHARGING
                            || status == BatteryManager.BATTERY_STATUS_FULL;
                }
            } catch (Exception ignored) {
            }
            StatFs stat = new StatFs(Environment.getDataDirectory().getPath());
            long freeBytes = stat.getAvailableBytes();
            long totalBytes = stat.getTotalBytes();
            Set<String> packages = new HashSet<String>();
            for (ResolveInfo ri : launchableApps()) {
                packages.add(ri.activityInfo.packageName);
            }
            out.put("battery", pct);
            out.put("charging", charging);
            out.put("free_gb", Math.round((freeBytes / 1073741824.0) * 10.0) / 10.0);
            out.put("total_gb", Math.round((totalBytes / 1073741824.0) * 10.0) / 10.0);
            out.put("apps", packages.size());
            out.put("model", (Build.MANUFACTURER + " " + Build.MODEL).trim());
            out.put("android", Build.VERSION.RELEASE);
            return out.toString();
        } catch (Exception exc) {
            return "{\"error\":\"Could not read phone stats.\"}";
        }
    }

    @JavascriptInterface
    public String missedCalls() {
        try {
            if (checkSelfPermission(Manifest.permission.READ_CALL_LOG) != PackageManager.PERMISSION_GRANTED) {
                runOnUiThread(new Runnable() {
                    @Override
                    public void run() {
                        requestPermissions(new String[]{Manifest.permission.READ_CALL_LOG}, 88);
                    }
                });
                return "{\"permission\":false,\"calls\":[]}";
            }
            JSONArray calls = new JSONArray();
            long since = System.currentTimeMillis() - 7L * 24L * 60L * 60L * 1000L;
            Cursor cursor = null;
            try {
                cursor = getContentResolver().query(
                        CallLog.Calls.CONTENT_URI,
                        new String[]{CallLog.Calls.NUMBER, CallLog.Calls.CACHED_NAME, CallLog.Calls.DATE, CallLog.Calls.TYPE},
                        CallLog.Calls.TYPE + "=? AND " + CallLog.Calls.DATE + ">=?",
                        new String[]{String.valueOf(CallLog.Calls.MISSED_TYPE), String.valueOf(since)},
                        CallLog.Calls.DATE + " DESC");
                if (cursor != null) {
                    int limit = 0;
                    while (cursor.moveToNext() && limit < 50) {
                        JSONObject item = new JSONObject();
                        String number = cursor.getString(0);
                        String name = cursor.getString(1);
                        long date = cursor.getLong(2);
                        item.put("number", number == null ? "" : number);
                        item.put("name", name == null ? "" : name);
                        item.put("when", String.valueOf(date));
                        calls.put(item);
                        limit++;
                    }
                }
            } finally {
                if (cursor != null) cursor.close();
            }
            JSONObject out = new JSONObject();
            out.put("permission", true);
            out.put("calls", calls);
            return out.toString();
        } catch (Exception exc) {
            return "{\"permission\":true,\"calls\":[],\"error\":\"Could not read the call log.\"}";
        }
    }

    @JavascriptInterface
    public boolean openPhonePanel(final String key) {
        final String panel = key == null ? "" : key.trim().toLowerCase(Locale.US);
        runOnUiThread(new Runnable() {
            @Override
            public void run() {
                String action;
                if ("wifi".equals(panel)) {
                    action = Settings.ACTION_WIFI_SETTINGS;
                } else if ("bluetooth".equals(panel)) {
                    action = Settings.ACTION_BLUETOOTH_SETTINGS;
                } else if ("data".equals(panel)) {
                    action = Settings.ACTION_DATA_USAGE_SETTINGS;
                } else if ("storage".equals(panel)) {
                    action = Settings.ACTION_INTERNAL_STORAGE_SETTINGS;
                } else if ("battery".equals(panel)) {
                    action = Settings.ACTION_BATTERY_SAVER_SETTINGS;
                } else if ("apps".equals(panel)) {
                    action = Settings.ACTION_APPLICATION_SETTINGS;
                } else if ("sound".equals(panel)) {
                    action = Settings.ACTION_SOUND_SETTINGS;
                } else if ("display".equals(panel)) {
                    action = Settings.ACTION_DISPLAY_SETTINGS;
                } else if ("notifications".equals(panel)) {
                    action = "android.settings.NOTIFICATION_SETTINGS";
                } else if ("location".equals(panel)) {
                    action = Settings.ACTION_LOCATION_SOURCE_SETTINGS;
                } else if ("security".equals(panel)) {
                    action = Settings.ACTION_SECURITY_SETTINGS;
                } else if ("accessibility".equals(panel)) {
                    action = Settings.ACTION_ACCESSIBILITY_SETTINGS;
                } else {
                    action = Settings.ACTION_SETTINGS;
                }
                try {
                    startActivity(new Intent(action));
                } catch (Exception exc) {
                    try {
                        startActivity(new Intent(Settings.ACTION_SETTINGS));
                    } catch (Exception ignored) {
                        Toast.makeText(MainActivity.this, "Open your phone Settings app.", Toast.LENGTH_LONG).show();
                    }
                }
            }
        });
        return true;
    }

    @JavascriptInterface
    public boolean openAppInfo(final String pkg) {
        if (pkg == null || pkg.trim().isEmpty()) {
            return false;
        }
        try {
            Intent intent = new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                    Uri.parse("package:" + pkg.trim()));
            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            startActivity(intent);
            return true;
        } catch (Exception exc) {
            return false;
        }
    }

    @JavascriptInterface
    public boolean uninstallApp(final String pkg) {
        if (pkg == null || pkg.trim().isEmpty()) {
            return false;
        }
        try {
            Intent intent = new Intent(Intent.ACTION_UNINSTALL_PACKAGE, Uri.parse("package:" + pkg.trim()));
            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            startActivity(intent);
            return true;
        } catch (Exception exc) {
            return false;
        }
    }

    private Button overlayButton(String label, View.OnClickListener listener) {
        Button button = new Button(this);
        button.setText(label);
        button.setAllCaps(false);
        button.setTextSize(12);
        button.setTextColor(Color.WHITE);
        button.setBackgroundColor(Color.parseColor("#0e7490"));
        button.setPadding(dp(8), 0, dp(8), 0);
        button.setMinimumWidth(0);
        button.setMinimumHeight(dp(36));
        button.setOnClickListener(listener);
        return button;
    }

    private TextView overlayText(String value) {
        TextView view = new TextView(this);
        view.setText(value);
        view.setTextColor(Color.parseColor("#e6fbff"));
        view.setTextSize(12);
        view.setPadding(dp(2), dp(4), dp(2), dp(4));
        return view;
    }

    private void showOverlayBubble() {
        if (overlayRoot != null) {
            overlayPanel.setVisibility(View.VISIBLE);
            fillOverlay("read");
            return;
        }
        overlayWindow = (WindowManager) getSystemService(WINDOW_SERVICE);
        overlayRoot = new LinearLayout(this);
        overlayRoot.setOrientation(LinearLayout.VERTICAL);
        TextView bubble = new TextView(this);
        bubble.setText("Clicker");
        bubble.setTextColor(Color.WHITE);
        bubble.setTextSize(14);
        bubble.setGravity(Gravity.CENTER);
        bubble.setPadding(dp(18), dp(12), dp(18), dp(12));
        bubble.setBackgroundColor(Color.parseColor("#0e7490"));
        bubble.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                if (overlayPanel.getVisibility() == View.VISIBLE) {
                    overlayPanel.setVisibility(View.GONE);
                } else {
                    overlayPanel.setVisibility(View.VISIBLE);
                    fillOverlay("read");
                }
            }
        });
        overlayRoot.addView(bubble);
        overlayPanel = new LinearLayout(this);
        overlayPanel.setOrientation(LinearLayout.VERTICAL);
        overlayPanel.setBackgroundColor(Color.parseColor("#f204121f"));
        overlayPanel.setPadding(dp(10), dp(8), dp(10), dp(8));
        overlayPanel.setVisibility(View.GONE);
        overlayStatus = new TextView(this);
        overlayStatus.setTextColor(Color.parseColor("#a5f3fc"));
        overlayStatus.setTextSize(12);
        overlayStatus.setPadding(0, 0, 0, dp(4));
        overlayPanel.addView(overlayStatus);
        LinearLayout row1 = new LinearLayout(this);
        row1.setOrientation(LinearLayout.HORIZONTAL);
        row1.addView(overlayButton("Read", new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                fillOverlay("read");
            }
        }));
        row1.addView(overlayButton("Apps", new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                fillOverlay("apps");
            }
        }));
        row1.addView(overlayButton("Back", new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                ClickerAccessibilityService.back();
            }
        }));
        row1.addView(overlayButton("Home", new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                ClickerAccessibilityService.home();
            }
        }));
        overlayPanel.addView(row1);
        LinearLayout row2 = new LinearLayout(this);
        row2.setOrientation(LinearLayout.HORIZONTAL);
        row2.addView(overlayButton("Recents", new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                ClickerAccessibilityService.recents();
            }
        }));
        row2.addView(overlayButton("Quick", new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                ClickerAccessibilityService.quickSettings();
            }
        }));
        row2.addView(overlayButton("Notify", new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                ClickerAccessibilityService.notifications();
            }
        }));
        overlayPanel.addView(row2);
        LinearLayout row3 = new LinearLayout(this);
        row3.setOrientation(LinearLayout.HORIZONTAL);
        row3.addView(overlayButton("Settings", new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                openPhoneControlSettings();
            }
        }));
        row3.addView(overlayButton("Hide", new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                overlayPanel.setVisibility(View.GONE);
            }
        }));
        overlayPanel.addView(row3);
        ScrollView scroll = new ScrollView(this);
        overlayContent = new LinearLayout(this);
        overlayContent.setOrientation(LinearLayout.VERTICAL);
        scroll.addView(overlayContent);
        overlayPanel.addView(scroll, new LinearLayout.LayoutParams(dp(290), dp(380)));
        overlayRoot.addView(overlayPanel);
        WindowManager.LayoutParams params = new WindowManager.LayoutParams(
                WindowManager.LayoutParams.WRAP_CONTENT, WindowManager.LayoutParams.WRAP_CONTENT,
                WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
                WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE, PixelFormat.TRANSLUCENT);
        params.gravity = Gravity.TOP | Gravity.START;
        params.x = dp(8);
        params.y = dp(150);
        try {
            overlayWindow.addView(overlayRoot, params);
        } catch (Exception exc) {
            overlayRoot = null;
            Toast.makeText(this, "Could not show the bubble. Allow Display over other apps for Clicker.", Toast.LENGTH_LONG).show();
        }
    }

    private void fillOverlay(String mode) {
        if (overlayContent == null) {
            return;
        }
        overlayContent.removeAllViews();
        if (!ClickerAccessibilityService.isReady()) {
            overlayStatus.setText("Phone control is off. Tap Settings, then turn on Clicker phone control in Accessibility.");
            overlayContent.addView(overlayText("Android needs you to allow Accessibility once. Then Clicker can open any app and tap its buttons."));
            return;
        }
        if ("apps".equals(mode)) {
            overlayStatus.setText("Open any app on this phone:");
            for (final ResolveInfo ri : launchableApps()) {
                final String pkg = ri.activityInfo.packageName;
                overlayContent.addView(overlayButton(String.valueOf(ri.loadLabel(getPackageManager())), new View.OnClickListener() {
                    @Override
                    public void onClick(View v) {
                        openApp(pkg);
                        overlayPanel.setVisibility(View.GONE);
                    }
                }));
            }
            return;
        }
        overlayStatus.setText("Read screen. Tap a button below to tap it in the app.");
        try {
            JSONObject data = new JSONObject(ClickerAccessibilityService.screenJson());
            if (!data.optBoolean("ok", false)) {
                overlayContent.addView(overlayText(data.optString("error", "Could not read the screen.")));
                return;
            }
            String text = data.optString("text", "");
            overlayContent.addView(overlayText(text.isEmpty()
                    ? "No readable text on this screen. Games drawn with pictures need touch controls or a human player."
                    : text));
            JSONArray items = data.optJSONArray("items");
            if (items != null) {
                for (int i = 0; i < items.length(); i++) {
                    JSONObject item = items.optJSONObject(i);
                    if (item == null) {
                        continue;
                    }
                    final double x = item.optDouble("x", 0);
                    final double y = item.optDouble("y", 0);
                    String label = item.optString("text", "?");
                    overlayContent.addView(overlayButton("Tap: " + label, new View.OnClickListener() {
                        @Override
                        public void onClick(View v) {
                            ClickerAccessibilityService.tap(x, y);
                            new Handler(Looper.getMainLooper()).postDelayed(new Runnable() {
                                @Override
                                public void run() {
                                    fillOverlay("read");
                                }
                            }, 600);
                        }
                    }));
                }
            }
        } catch (Exception exc) {
            overlayContent.addView(overlayText("Could not read the screen."));
        }
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode != REQ_LISTEN) {
            return;
        }
        listening = false;
        String text = "";
        if (resultCode == RESULT_OK && data != null) {
            ArrayList<String> results = data.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS);
            if (results != null && !results.isEmpty() && results.get(0) != null) {
                text = results.get(0);
            }
        }
        if (!text.trim().isEmpty()) {
            jsCall("window.clickerHeard && window.clickerHeard(" + JSONObject.quote(text) + ")");
        } else {
            jsCall("window.clickerListenStopped && window.clickerListenStopped()");
        }
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] grantResults) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults);
        boolean granted = grantResults != null && grantResults.length > 0 && grantResults[0] == PackageManager.PERMISSION_GRANTED;
        if (requestCode == REQ_CONTACTS) {
            final String target = pendingCallTarget;
            pendingCallTarget = "";
            if (granted && target != null && !target.isEmpty()) {
                final String number = resolvePhoneNumber(target);
                if (number == null) {
                    Toast.makeText(this, "No contact found named " + target + ".", Toast.LENGTH_LONG).show();
                } else if (checkSelfPermission(Manifest.permission.CALL_PHONE) != PackageManager.PERMISSION_GRANTED) {
                    pendingCallNumber = number;
                    runOnUiThread(new Runnable() {
                        @Override
                        public void run() {
                            requestPermissions(new String[]{Manifest.permission.CALL_PHONE}, REQ_CALL);
                        }
                    });
                } else {
                    placeCall(number);
                }
            }
            return;
        }
        if (requestCode == REQ_CALL) {
            final String number = pendingCallNumber;
            pendingCallNumber = "";
            if (number != null && !number.isEmpty()) {
                if (granted) {
                    placeCall(number);
                } else {
                    openDialer(number);
                }
            }
        }
    }

    @Override
    protected void onDestroy() {
        listening = false;
        liveListening = false;
        if (liveRecognizer != null) {
            try { liveRecognizer.cancel(); } catch (Exception ignored) {}
            try { liveRecognizer.destroy(); } catch (Exception ignored) {}
            liveRecognizer = null;
        }
        currentUtteranceId = null;
        ttsReady = false;
        if (tts != null) {
            tts.stop();
            tts.shutdown();
        }
        if (overlayRoot != null && overlayWindow != null) {
            try {
                overlayWindow.removeView(overlayRoot);
            } catch (Exception ignored) {
            }
            overlayRoot = null;
        }
        if (web != null) {
            web.destroy();
        }
        super.onDestroy();
    }

    @Override
    public void onBackPressed() {
        if (web != null && web.canGoBack()) {
            web.goBack();
        } else {
            super.onBackPressed();
        }
    }
}
