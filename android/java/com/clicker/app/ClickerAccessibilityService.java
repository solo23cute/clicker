package com.clicker.app;

import android.accessibilityservice.AccessibilityService;
import android.accessibilityservice.AccessibilityServiceInfo;
import android.accessibilityservice.GestureDescription;
import android.content.Intent;
import android.graphics.Path;
import android.graphics.Rect;
import android.os.Handler;
import android.os.Looper;
import android.view.accessibility.AccessibilityEvent;
import android.view.accessibility.AccessibilityNodeInfo;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.HashSet;
import java.util.Set;
import java.util.concurrent.Callable;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

/**
 * Lets Clicker read the screen of any app on the phone and tap, swipe, go Back or go Home.
 * The user must turn this service on in Android Settings > Accessibility. Android does not
 * let any app control other apps without this permission.
 */
public class ClickerAccessibilityService extends AccessibilityService {
    private static volatile ClickerAccessibilityService instance;

    @Override
    protected void onServiceConnected() {
        super.onServiceConnected();
        instance = this;
        try {
            AccessibilityServiceInfo info = getServiceInfo();
            if (info != null) {
                info.eventTypes = AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED
                        | AccessibilityEvent.TYPE_WINDOW_CONTENT_CHANGED;
                info.feedbackType = AccessibilityServiceInfo.FEEDBACK_GENERIC;
                info.flags |= AccessibilityServiceInfo.FLAG_RETRIEVE_INTERACTIVE_WINDOWS;
                setServiceInfo(info);
            }
        } catch (Exception ignored) {
        }
    }

    @Override
    public void onAccessibilityEvent(AccessibilityEvent event) {
    }

    @Override
    public void onInterrupt() {
    }

    @Override
    public boolean onUnbind(Intent intent) {
        if (instance == this) {
            instance = null;
        }
        return super.onUnbind(intent);
    }

    @Override
    public void onDestroy() {
        if (instance == this) {
            instance = null;
        }
        super.onDestroy();
    }

    public static boolean isReady() {
        return instance != null;
    }

    public static String screenJson() {
        ClickerAccessibilityService service = instance;
        if (service == null) {
            try {
                return new JSONObject().put("ok", false)
                        .put("error", "Phone control is off. Turn it on in Android Settings > Accessibility > Clicker phone control.")
                        .toString();
            } catch (Exception exc) {
                return "{\"ok\":false}";
            }
        }
        try {
            AccessibilityNodeInfo root = service.getRootInActiveWindow();
            JSONObject out = new JSONObject();
            JSONArray items = new JSONArray();
            Set<String> seen = new HashSet<String>();
            StringBuilder text = new StringBuilder();
            collect(root, text, items, seen, 0);
            out.put("ok", true);
            out.put("text", text.toString().trim());
            out.put("items", items);
            return out.toString();
        } catch (Exception exc) {
            try {
                return new JSONObject().put("ok", false)
                        .put("error", "Could not read the screen.").toString();
            } catch (Exception ignored) {
                return "{\"ok\":false}";
            }
        }
    }

    private static void collect(AccessibilityNodeInfo node, StringBuilder text, JSONArray items,
                                Set<String> seen, int depth) {
        if (node == null || depth > 30 || text.length() > 7000) {
            return;
        }
        try {
            CharSequence label = node.getText();
            if (label == null || label.toString().trim().isEmpty()) {
                label = node.getContentDescription();
            }
            String value = label == null ? "" : label.toString().trim().replaceAll("\\s+", " ");
            if (!value.isEmpty() && value.length() <= 160) {
                String key = "t:" + value;
                if (seen.add(key)) {
                    if (text.length() > 0) {
                        text.append('\n');
                    }
                    text.append(value);
                }
                if ((node.isClickable() || node.isCheckable() || node.isEditable()) && items.length() < 40) {
                    Rect rect = new Rect();
                    node.getBoundsInScreen(rect);
                    if (rect.width() > 0 && rect.height() > 0) {
                        JSONObject item = new JSONObject();
                        item.put("text", value.length() > 80 ? value.substring(0, 80) : value);
                        item.put("x", rect.centerX());
                        item.put("y", rect.centerY());
                        items.put(item);
                    }
                }
            }
            int count = node.getChildCount();
            for (int i = 0; i < count; i++) {
                AccessibilityNodeInfo child = node.getChild(i);
                if (child != null) {
                    collect(child, text, items, seen, depth + 1);
                    try {
                        child.recycle();
                    } catch (Exception ignored) {
                    }
                }
            }
        } catch (Exception ignored) {
        }
    }

    private static boolean onMain(final Callable<Boolean> action) {
        if (instance == null) {
            return false;
        }
        final boolean[] result = {false};
        final CountDownLatch latch = new CountDownLatch(1);
        new Handler(Looper.getMainLooper()).post(new Runnable() {
            @Override
            public void run() {
                try {
                    result[0] = action.call();
                } catch (Exception ignored) {
                }
                latch.countDown();
            }
        });
        try {
            latch.await(1200, TimeUnit.MILLISECONDS);
        } catch (Exception ignored) {
        }
        return result[0];
    }

    public static boolean tap(final double x, final double y) {
        return onMain(new Callable<Boolean>() {
            @Override
            public Boolean call() {
                Path path = new Path();
                path.moveTo((float) x, (float) y);
                GestureDescription.StrokeDescription stroke =
                        new GestureDescription.StrokeDescription(path, 0, 80);
                return instance.dispatchGesture(
                        new GestureDescription.Builder().addStroke(stroke).build(), null, null);
            }
        });
    }

    public static boolean swipe(final double x1, final double y1, final double x2, final double y2, final long ms) {
        return onMain(new Callable<Boolean>() {
            @Override
            public Boolean call() {
                Path path = new Path();
                path.moveTo((float) x1, (float) y1);
                path.lineTo((float) x2, (float) y2);
                long dur = Math.max(80, Math.min(2000, ms));
                GestureDescription.StrokeDescription stroke =
                        new GestureDescription.StrokeDescription(path, 0, dur);
                return instance.dispatchGesture(
                        new GestureDescription.Builder().addStroke(stroke).build(), null, null);
            }
        });
    }

    public static boolean back() {
        return onMain(new Callable<Boolean>() {
            @Override
            public Boolean call() {
                return instance.performGlobalAction(GLOBAL_ACTION_BACK);
            }
        });
    }

    public static boolean home() {
        return onMain(new Callable<Boolean>() {
            @Override
            public Boolean call() {
                return instance.performGlobalAction(GLOBAL_ACTION_HOME);
            }
        });
    }

    public static boolean recents() {
        return onMain(new Callable<Boolean>() {
            @Override
            public Boolean call() {
                return instance.performGlobalAction(GLOBAL_ACTION_RECENTS);
            }
        });
    }

    public static boolean notifications() {
        return onMain(new Callable<Boolean>() {
            @Override
            public Boolean call() {
                return instance.performGlobalAction(GLOBAL_ACTION_NOTIFICATIONS);
            }
        });
    }

    public static boolean quickSettings() {
        return onMain(new Callable<Boolean>() {
            @Override
            public Boolean call() {
                return instance.performGlobalAction(GLOBAL_ACTION_QUICK_SETTINGS);
            }
        });
    }
}
