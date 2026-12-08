// Daily YouTube uploader. Runs inside YOUR Google account (no token expiry).
// Reads the newest video from the GitHub release, uploads it to YouTube,
// and emails you on success, failure, or when no new video is being made.

var REPO = "samplegmail300-cyber/Agent-";
var PRIVACY = "private"; // change to "public" when you are happy with the videos
var BASE = "https://github.com/" + REPO + "/releases/download/latest/";
var STALE_HOURS = 20;    // runs once a day: if the video is older than this, GitHub did not make a new one

function notify_(subject, body) {
  var to = Session.getEffectiveUser().getEmail();
  MailApp.sendEmail(to, subject, body);
}

// Send an alert at most once every `hours` hours for the same `key`.
function alertOnce_(key, hours, subject, body) {
  var props = PropertiesService.getScriptProperties();
  var last = Number(props.getProperty("alert_" + key) || 0);
  if (Date.now() - last < hours * 3600 * 1000) return;
  notify_(subject, body);
  props.setProperty("alert_" + key, String(Date.now()));
}

function checkAndUpload() {
  try {
    run_();
  } catch (e) {
    alertOnce_("error", 6, "Shorts agent: upload FAILED", String(e) + "\n\n" + (e.stack || ""));
    throw e;
  }
}

// Network hiccups ("Address unavailable") are temporary: retry a few times.
function fetch_(url) {
  var err;
  for (var i = 0; i < 4; i++) {
    try {
      var res = UrlFetchApp.fetch(url, {muteHttpExceptions: true, followRedirects: true});
      if (res.getResponseCode() === 200) return res;
      err = new Error("HTTP " + res.getResponseCode() + " for " + url);
    } catch (e) {
      err = e;
    }
    Utilities.sleep(15000 * (i + 1));
  }
  throw err;
}

function run_() {
  var props = PropertiesService.getScriptProperties();
  var metaRes = fetch_(BASE + "meta.json");
  var meta = JSON.parse(metaRes.getContentText());

  // Stale check: id looks like 20261206-083659 (UTC)
  var m = /^(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})(\d{2})$/.exec(meta.id);
  if (m) {
    var made = Date.UTC(+m[1], +m[2] - 1, +m[3], +m[4], +m[5], +m[6]);
    var ageH = (Date.now() - made) / 3600000;
    if (ageH > STALE_HOURS) {
      alertOnce_("stale", 12, "Shorts agent: no new video for " + Math.round(ageH) + " hours",
        "GitHub has not made a new video recently. Open the Actions tab of https://github.com/" + REPO +
        "/actions and check the latest run (or whether the workflow got disabled).");
    }
  }

  if (props.getProperty("lastId") === meta.id) {
    Logger.log("Nothing new.");
    return;
  }
  var blob = fetch_(BASE + "video.mp4").getBlob().setName("video.mp4");
  var resource = {
    snippet: {title: meta.title, description: meta.description, tags: meta.tags, categoryId: "27"},
    status: {privacyStatus: PRIVACY, selfDeclaredMadeForKids: false}
  };
  var video = YouTube.Videos.insert(resource, "snippet,status", blob);
  props.setProperty("lastId", meta.id);
  var url = "https://youtube.com/watch?v=" + video.id;
  Logger.log("Uploaded: " + url);
  notify_("Shorts agent: video uploaded", meta.title + "\n\n" + url + "\n\nPrivacy: " + PRIVACY);
}

// Run this ONCE: it creates ONE daily trigger (runs between 7 and 8 AM Pakistan time).
function setup() {
  ScriptApp.getProjectTriggers().forEach(function (t) { ScriptApp.deleteTrigger(t); });
  ScriptApp.newTrigger("checkAndUpload").timeBased().atHour(7).everyDays(1).create();
  notify_("Shorts agent: notifications are on", "You will get an email for every upload, failure, or missing video.");
  Logger.log("Trigger created.");
}
