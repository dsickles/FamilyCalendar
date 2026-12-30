#!/usr/bin/env python3
"""Run the actual wireless-debugging methods against host settings/permission fakes.

Requires Python 3 and a JDK on PATH. No Android device, SDK or third-party packages.
This checks when the setting is written, not how Android reacts to it.
"""
from pathlib import Path
import subprocess
import tempfile


SOURCE = Path(__file__).resolve().parent / "src/com/wesbos/homehq/MainActivity.java"
text = SOURCE.read_text(encoding="utf-8")
start = text.index("  private void applyWifiAdbFlag(Intent intent) {")
end = text.index("\n  private boolean wifiConnected()", start)
methods = text[start:end]

HARNESS = r'''
package com.wesbos.homehq;
import java.util.ArrayList;
import java.util.List;

class Handler {
  final List<Runnable> tasks = new ArrayList<>();
  void removeCallbacks(Runnable r) { tasks.remove(r); }
  void postDelayed(Runnable r, long delayMillis) { tasks.add(r); }
  void runAll() {
    List<Runnable> due = new ArrayList<>(tasks);
    tasks.clear();
    for (Runnable r : due) r.run();
  }
}
class PackageManager { static final int PERMISSION_GRANTED = 0; }
class Log {
  static void i(String tag, String msg) {}
  static void w(String tag, String msg) {}
}
class Intent {
  final Boolean extra;
  Intent(Boolean extra) { this.extra = extra; }
  boolean hasExtra(String key) { return extra != null; }
  boolean getBooleanExtra(String key, boolean fallback) { return extra != null ? extra : fallback; }
}
class Prefs {
  Boolean saved;
  Prefs edit() { return this; }
  Prefs putBoolean(String key, boolean value) { saved = value; return this; }
  void apply() {}
  boolean getBoolean(String key, boolean fallback) { return saved != null ? saved : fallback; }
}
class Settings {
  static class Global {
    static int value, writes;
    static boolean refuse;
    static int getInt(Object resolver, String key, int fallback) { return value; }
    static boolean putInt(Object resolver, String key, int v) {
      if (refuse) throw new SecurityException("permission revoked");
      value = v; writes++; return true;
    }
  }
}
public class WifiAdbHarness {
  static final String TAG = "test", PREFS = "kiosk", PREF_WIFI_ADB = "wifi_adb",
      ADB_WIFI_ENABLED = "adb_wifi_enabled";
  static final int MODE_PRIVATE = 0;
  static final long WIFI_ADB_DELAY_MS = 10000;
  final Handler handler = new Handler();
  final Prefs prefs = new Prefs();
  final Runnable wifiAdb = this::enableWifiAdb;
  int permission;
  boolean wifi = true;
  WifiAdbHarness() {
    Settings.Global.value = Settings.Global.writes = 0;
    Settings.Global.refuse = false;
  }
  int checkSelfPermission(String value) { return permission; }
  Object getContentResolver() { return null; }
  Prefs getSharedPreferences(String name, int mode) { return prefs; }
  boolean wifiConnected() { return wifi; }

__METHODS__

  static void check(String name, boolean ok) {
    if (!ok) throw new AssertionError(name);
    System.out.println("PASS " + name);
  }
  public static void main(String[] args) {
    WifiAdbHarness a = new WifiAdbHarness();
    a.applyWifiAdbFlag(new Intent(null));
    a.scheduleWifiAdb();
    check("off by default: nothing scheduled or written",
        a.handler.tasks.isEmpty() && Settings.Global.writes == 0);

    a = new WifiAdbHarness();
    a.applyWifiAdbFlag(new Intent(true));
    check("opting in saves it and waits before writing",
        a.prefs.saved && a.handler.tasks.size() == 1 && Settings.Global.writes == 0);
    a.handler.runAll();
    check("then turns wireless debugging on once",
        Settings.Global.value == 1 && Settings.Global.writes == 1 && a.handler.tasks.isEmpty());

    a = new WifiAdbHarness();
    a.prefs.saved = true;
    a.wifi = false;
    a.applyWifiAdbFlag(new Intent(null));
    a.handler.runAll();
    check("restart before Wi-Fi is up: no write", Settings.Global.writes == 0);
    a.wifi = true;
    a.scheduleWifiAdb();
    a.scheduleWifiAdb();
    check("several network changes make one attempt", a.handler.tasks.size() == 1);
    a.handler.runAll();
    check("Wi-Fi connected after restart: turned on", Settings.Global.value == 1 && Settings.Global.writes == 1);
    a.scheduleWifiAdb();
    a.handler.runAll();
    check("already on: not written again", Settings.Global.writes == 1);

    a.scheduleWifiAdb();
    a.applyWifiAdbFlag(new Intent(false));
    check("opting out turns it off and cancels the attempt",
        !a.prefs.saved && Settings.Global.value == 0 && a.handler.tasks.isEmpty());

    a = new WifiAdbHarness();
    a.permission = -1;
    a.applyWifiAdbFlag(new Intent(true));
    a.handler.runAll();
    check("no grant: nothing written", Settings.Global.writes == 0);

    a = new WifiAdbHarness();
    Settings.Global.refuse = true;
    a.applyWifiAdbFlag(new Intent(true));
    a.handler.runAll();
    check("write refused: no crash", Settings.Global.value == 0);
  }
}
'''

with tempfile.TemporaryDirectory(prefix="homehq-wifi-adb-") as directory:
    root = Path(directory)
    java = root / "WifiAdbHarness.java"
    java.write_text(HARNESS.replace("__METHODS__", methods), encoding="utf-8")
    subprocess.run(["javac", "--release", "8", "-d", str(root), str(java)],
                   check=True, timeout=30)
    subprocess.run(["java", "-cp", str(root), "com.wesbos.homehq.WifiAdbHarness"],
                   check=True, timeout=30)
