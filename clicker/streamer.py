"""Streamer coach: remember who the user is as a streamer and give honest, practical tips."""

import json
import os

from . import config as config_mod

FIELDS = ("name", "platform", "handle", "followers", "avg_viewers", "games", "schedule", "setup", "goals", "hours")


def streamer_path():
    override = os.environ.get("CLICKER_STREAMER")
    if override:
        return override
    return os.path.join(config_mod.data_dir(), "streamer.json")


def load_profile():
    try:
        with open(streamer_path(), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _clean(value):
    if value is None:
        return ""
    if isinstance(value, bool):
        return ""
    if isinstance(value, int):
        return value
    return " ".join(str(value).split())[:300]


def save_profile(**values):
    profile = load_profile()
    changed = []
    for key in FIELDS:
        if key in values:
            value = _clean(values[key])
            if value == "" or value is None:
                continue
            if key in ("followers", "avg_viewers", "hours"):
                try:
                    value = int(float(value))
                except (TypeError, ValueError):
                    value = str(value)[:40]
            profile[key] = value
            changed.append(key)
    path = streamer_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(profile, f, indent=1)
    return profile, changed


def _num(value):
    try:
        if isinstance(value, (int, float)):
            return float(value)
        text = str(value or "").strip().lower().replace(",", "")
        if text.endswith("k"):
            return float(text[:-1]) * 1000.0
        if text.endswith("m"):
            return float(text[:-1]) * 1000000.0
        return float(text)
    except Exception:
        return 0.0


def level_of(profile):
    followers = _num(profile.get("followers"))
    avg = _num(profile.get("avg_viewers"))
    if followers >= 100000 or avg >= 500:
        return "established"
    if followers >= 10000 or avg >= 50:
        return "growing"
    if followers >= 1000 or avg >= 10:
        return "small but moving"
    if followers > 0 or avg > 0 or profile.get("name"):
        return "early"
    return "unknown"


TRUTH = {
    "unknown": "You have not told me your numbers yet, so here is the honest truth: everyone starts at zero, and the plan below works from zero. Tell me your followers and average viewers and I will be exact.",
    "early": "Here is the honest truth: you are not that popular yet. Your numbers are small, and that is normal at the start. The good news is that small channels grow fastest when they fix the basics and show up on a steady schedule. I can help you do that, step by step.",
    "small but moving": "Here is the honest truth: you are still small, but you are moving. You are not popular yet, and that is fine. You have a spark now: keep the schedule, make louder first seconds, and post clips between streams.",
    "growing": "Here is the honest truth: you are growing, but you are not big yet. You have proof that people watch. Now make it steady: same days, same energy, better sound and stronger titles.",
    "established": "Here is the honest truth: you have a real audience now. The next step is keeping them close and turning watchers into a community.",
}


def profile_text():
    profile = load_profile()
    parts = []
    labels = (("name", "Name"), ("platform", "Platform"), ("handle", "Handle"), ("followers", "Followers"),
              ("avg_viewers", "Average viewers"), ("games", "Games"), ("schedule", "Schedule"),
              ("hours", "Hours per week"), ("setup", "Setup"), ("goals", "Goals"))
    for key, label in labels:
        if profile.get(key) not in (None, ""):
            parts.append("%s: %s" % (label, profile[key]))
    if not parts:
        return "No streamer profile saved yet. Ask the user about their channel when they ask for stream help."
    return "Streamer profile of the user (who they are as a streamer): " + "; ".join(parts) + ". Level: " + level_of(profile) + "."


def profile_prompt():
    profile = load_profile()
    if not any(profile.get(key) for key in FIELDS):
        return ""
    return "What you know about the user as a streamer:\n" + profile_text() + "\n"


def panel_text():
    profile = load_profile()
    if not any(profile.get(key) for key in FIELDS):
        return ("No streamer profile yet.\n\nTell Clicker about your channel: your streamer name, "
                "platform (Twitch, YouTube, TikTok), games, followers, average viewers, schedule and setup. "
                "Then ask: \"Who am I as a streamer, and how do I grow?\"")
    lines = ["Who you are as a streamer", ""]
    labels = (("name", "Name"), ("platform", "Platform"), ("handle", "Handle"), ("followers", "Followers"),
              ("avg_viewers", "Average viewers"), ("games", "Games"), ("schedule", "Schedule"),
              ("hours", "Hours per week"), ("setup", "Setup"), ("goals", "Goals"))
    for key, label in labels:
        if profile.get(key) not in (None, ""):
            lines.append("%s: %s" % (label, profile[key]))
    lines += ["", "The honest truth", TRUTH[level_of(profile)], "",
              "Ask the Stream tab buttons or type in Clicker for a full review, quality tips and ideas."]
    return "\n".join(lines)


def _review(profile):
    name = profile.get("name") or "streamer"
    platform = profile.get("platform") or "your platform"
    games = profile.get("games") or "your main game"
    level = level_of(profile)
    lines = []
    lines.append("Who you are as a streamer")
    lines.append("- Name: %s (%s%s)" % (name, platform, (", " + str(profile.get("handle"))) if profile.get("handle") else ""))
    lines.append("- Followers: %s | Average viewers: %s" % (profile.get("followers", "not told yet"), profile.get("avg_viewers", "not told yet")))
    lines.append("- Games: %s | Schedule: %s | Hours a week: %s" % (games, profile.get("schedule", "not set"), profile.get("hours", "not told yet")))
    lines.append("- Setup: %s | Goals: %s" % (profile.get("setup", "not told yet"), profile.get("goals", "not set yet")))
    lines.append("- Where you are: %s" % level)
    lines.append("")
    lines.append("The honest truth")
    lines.append(TRUTH[level])
    lines.append("")
    lines.append("What is already good")
    good = []
    if profile.get("games"):
        good.append("You know your game or niche (%s). Lean into it." % games)
    if profile.get("goals"):
        good.append("You have a goal: %s. Write it where you can see it every stream." % profile.get("goals"))
    if profile.get("schedule"):
        good.append("You already plan to stream: %s. Keep it." % profile.get("schedule"))
    if profile.get("setup"):
        good.append("You have a setup to work with: %s. We can tune it before buying anything new." % profile.get("setup"))
    good.append("You asked for honest feedback. That is the number one sign a channel will grow.")
    lines += ["- " + item for item in good[:5]]
    lines.append("")
    lines.append("Fix these first (this week)")
    fixes = []
    if not profile.get("schedule"):
        fixes.append("Set a simple schedule: 3 fixed days, same hour, 2 hours each. Write it in your channel bio.")
    if not profile.get("avg_viewers"):
        fixes.append("Tell me your average viewers so the plan matches your real size.")
    fixes += [
        "Sound first: viewers forgive a blurry picture but leave bad audio. Use a quiet room, mic close to your mouth, and in OBS add Noise Suppression, a Noise Gate at -35 dB, a Compressor and a Limiter at -3 dB.",
        "Say the first 10 seconds: name the game, the goal of today's stream and one question for chat. Skip long silent intros.",
        "Talk every few seconds even at 0 viewers. Describe what you do and why. Clips and new viewers need your voice.",
        "Ask a question every 5 minutes and read names out loud when people arrive or follow.",
        "After each stream, post one short clip (15-30 seconds) of your best moment with a clear caption.",
        "Title every stream as: game + hook + feeling, for example '%s - no hit run, come cheer or laugh'." % games,
    ]
    lines += ["- " + item for item in fixes[:7]]
    lines.append("")
    lines.append("7-day plan")
    plan = [
        "Day 1: Set your schedule and update your bio with the days, hour and your goal.",
        "Day 2: Tune OBS and audio with the quality tips (ask me for quality tips). Do a 2-minute test recording and listen back with headphones.",
        "Day 3: Stream for 2 hours. Talk nonstop. Ask a question every 5 minutes.",
        "Day 4: Cut one clip from day 3 and post it with a caption and a question.",
        "Day 5: Stream 2 hours. Try one new segment, like a challenge or a viewer vote.",
        "Day 6: Rest and reply to every comment. Watch one small streamer you like and note 3 things they do well.",
        "Day 7: Stream 2 hours, then write down what worked and what to change next week. Tell me your new numbers.",
    ]
    lines += ["- " + item for item in plan]
    lines.append("")
    lines.append("Next steps with me")
    lines += [
        "- Ask for quality tips to tune OBS, bitrate, mic and camera.",
        "- Ask for content ideas for %s." % games,
        "- Ask me to make an overlay, panel card or logo with make_design.",
        "- Say 'vibe code' to build a stream tool (alerts, timer, goal tracker) for your channel.",
        "- Tell me your new numbers after each week and I will update the plan.",
    ]
    return "\n".join(lines)


def _quality():
    return "\n".join([
        "Stream quality tips (start with audio, then video)",
        "",
        "1. Bitrate and resolution (for Twitch and YouTube)",
        "- 1080p at 30 fps: 4500 kbps video",
        "- 1080p at 60 fps: 6000 kbps video",
        "- 936p at 60 fps: 6000 kbps video (safer for most uploads)",
        "- 720p at 60 fps: 4500 kbps video",
        "- Your upload speed should be at least 1.4 times the bitrate. Test it, then use wired Ethernet for the stream PC.",
        "- Audio: 48 kHz, stereo, 160 kbps AAC.",
        "",
        "2. OBS encoder",
        "- Use your GPU encoder: NVENC (NVIDIA), AMF (AMD) or Quick Sync (Intel). It keeps the game smooth.",
        "- Use x264 only if you have no supported GPU or you stream at very high bitrate.",
        "- Keyframe interval 2 seconds. Profile high. Leave Lookahead off if the PC stutters.",
        "- Watch the OBS stats bar for dropped frames. If frames drop, lower output resolution first, then bitrate.",
        "",
        "3. Microphone (the biggest upgrade)",
        "- Mic 10 to 15 cm from your mouth, slightly off to one side so plosives (p, b sounds) are softer.",
        "- Soft furniture or a blanket behind you, never a bare wall.",
        "- In OBS filters: Noise Suppression (RNNoise), Noise Gate -35 dB, Compressor 4:1 at -18 dB, Limiter -3 dB.",
        "- Record 60 seconds and listen with headphones at normal volume. Aim for speech peaks near -6 dB.",
        "",
        "4. Camera and lighting",
        "- Light on your face from the front at 45 degrees, not behind you. A soft ring light or a window works.",
        "- Camera at eye level, you in the middle third of the frame, a little space above your head.",
        "- Clean the background: no brightness behind you, no clutter in view.",
        "- Set the camera to manual focus and lock exposure if your camera app allows it.",
        "",
        "5. Scene layout",
        "- Game fills the screen, camera small at the bottom right, no thick border.",
        "- One thin alert bar or counters at the top. Keep the overlay clean so the game stays visible.",
        "- Add a short starting-soon scene with your schedule.",
        "- Turn alerts, sounds and phone notifications down. Check them in a recording.",
        "",
        "6. Test every change",
        "- Record 2 minutes locally and watch it on a phone. Check text readability and sound.",
        "- Ask me to make an overlay or panel with make_design, then export and share it.",
    ])


def _ideas(profile):
    games = profile.get("games") or "your main game"
    return "\n".join([
        "Content ideas for %s" % games,
        "",
        "1. Challenge run: pick one rule for the night (no healing, only one weapon, speed goal) and name it.",
        "2. Fan vote night: chat picks the route, loadout or rule at the start.",
        "3. Tier list stream: rank weapons, maps, bosses or characters and argue for your picks.",
        "4. First-time eyes: try a new game or genre for one hour and react honestly.",
        "5. Coaching a viewer: help someone from chat beat a level. It creates talk and clips.",
        "6. Highlight review: watch your best clip from last week and break down why it worked.",
        "7. Countdown or milestone: every follow adds one small thing to a list, like one more map or one silly rule.",
        "8. Collab or community game night: invite one small streamer in the same game and play a friendly match.",
        "9. Speedrun basics: learn a short route for one level and race your own time on stream.",
        "10. Story night: play a story game in chapters and let chat vote on choices.",
        "",
        "For each idea, the title formula is: game + hook + feeling. Example: '%s - fan-vote run! You pick every choice'." % games,
        "Pick one idea, stream it twice, then clip the best 20 seconds.",
    ])


def _setup():
    return "\n".join([
        "Free stream setup guide (Twitch, YouTube and multi-stream)",
        "1. Start with one platform. Make a Twitch or YouTube account and turn on 2-step login. Do not buy followers or views.",
        "2. Install OBS Studio (free, obsproject.com). Run the Auto-Configuration Wizard and pick the 'Optimize for streaming' option.",
        "3. In OBS Settings > Stream, pick Twitch or YouTube, then connect your account with the sign-in button. Do not paste a stream key anywhere except OBS.",
        "4. Add sources: Game Capture or Display Capture for the screen, Video Capture Device for your camera, Audio Input Capture for your mic.",
        "5. Sound check: talk, then watch the mic meter in OBS. Peaks should stay near -12 dB to -6 dB, not in the red.",
        "6. Stop background music from playing on stream: in OBS Settings > Audio set Desktop Audio to Disabled, then add Application Audio Capture for the game only (OBS 30 or newer on Windows 10/11). If you still want music on stream, add a separate Audio Output Capture for the music app and route it to a second track, then keep that track out of the stream output. On Twitch, copyrighted music in VODs gets muted, so use royalty-free music like StreamBeats or the free YouTube Audio Library.",
        "7. Multi-stream to Twitch and YouTube at the same time: use Restream (free plan) or Streamlabs Multistream, or the free Aitum Multistream OBS plugin with multiple RTMP outputs. Keep the same bitrate or lower it a little, because two streams use double upload speed. Test with a private or unlisted stream for 5 minutes first.",
        "8. Make it watchable: add a Starting Soon scene, a short title like 'Game - rank push', and talk even when chat is quiet.",
        "9. Test recording: record 2 minutes, listen with headphones, then go live.",
        "Ask for quality tips for OBS settings, content ideas, or a 7-day plan.",
    ])


def streamer_coach(action="review", **values):
    action = str(action or "review").strip().lower()
    fields = {key: values.get(key) for key in FIELDS if values.get(key) not in (None, "")}
    if action in ("save", "update", "remember", "set"):
        if fields:
            profile, changed = save_profile(**fields)
            level = level_of(profile)
            return ("Saved your streamer profile (%s).\nHonest read: %s\nAsk for a review, quality tips or content ideas whenever you want."
                    % (", ".join(changed), TRUTH[level]))
        profile = load_profile()
        if not any(profile.get(key) for key in FIELDS):
            return ("I do not know your channel yet. Tell me your streamer name, platform, games, followers, average viewers, "
                    "schedule and setup. If you do not know a number yet, say so and we start from zero.")
        return "Your streamer profile is already saved. Ask for a review, quality tips or content ideas, or update any field."
    if action in ("quality", "obs", "tips"):
        return _quality()
    if action in ("setup", "guide", "multistream", "music", "howto"):
        return _setup()
    if action in ("ideas", "content"):
        return _ideas(load_profile())
    return _review(load_profile())
