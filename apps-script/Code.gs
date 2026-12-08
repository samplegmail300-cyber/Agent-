// YouTube uploader for two GitHub releases. Runs inside YOUR Google account (no token expiry).
//   "latest" = daily facts video      "promo" = brand advertisement (Mon/Wed/Fri)
// Uploads new videos, emails you on success / failure / missing video.
// For promo videos the email also contains a ready-to-paste LinkedIn / X post.

var REPO = "samplegmail300-cyber/Agent-";
var PRIVACY = "private"; // change to "public" when you are happy with the videos
var STALE_HOURS = 20;    // facts video runs once a day: older than this = GitHub did not make a new one
var FEEDS = [
  {tag: "latest", daily: true},
  {tag: "promo", daily: false}
];

function notify_(subject, body) {
  MailApp.sendEmail(Session.getEffectiveUser().getEmail(), subject, body);
}

// Send an alert at most once every `hours` hours for the same `key`.
function alertOnce_(key, hours, subject, body) {
  var props = PropertiesService.getScriptProperties();
  var last = Number(props.getProperty("alert_" + key) || 0);
  if (Date.now() - last < hours * 3600 * 1000) return;
  notify_(subject, body);
  props.setProperty("alert_" + key, String(Date.now()));
}

// Network hiccups ("Address unavailable") are temporary: retry a few times.
function fetch_(url) {
  var err;
  for (var i = 0; i < 4; i++) {
    try {
      var res = UrlFetchApp.fetch(url, {muteHttpExceptions: true, followRedirects: true});
      if (res.getResponseCode() === 200) return res;
      err = new Error("HTTP " + res.getResponseCode() + " for " + url);
      if (res.getResponseCode() === 404) break; // release does not exist (yet)
    } catch (e) {
      err = e;
    }
    Utilities.sleep(15000 * (i + 1));
  }
  throw err;
}

function checkAndUpload() {
  FEEDS.forEach(function (feed) {
    try {
      run_(feed);
    } catch (e) {
      alertOnce_("error_" + feed.tag, 6, "Shorts agent (" + feed.tag + "): upload FAILED",
        String(e) + "\n\n" + (e.stack || ""));
    }
  });
}

function run_(feed) {
  var props = PropertiesService.getScriptProperties();
  var base = "https://github.com/" + REPO + "/releases/download/" + feed.tag + "/";
  var metaRes;
  try {
    metaRes = fetch_(base + "meta.json");
  } catch (e) {
    if (!feed.daily && /HTTP 404/.test(String(e))) return; // no promo video made yet: fine
    throw e;
  }
  var meta = JSON.parse(metaRes.getContentText());

  if (feed.daily) {
    var m = /^(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})(\d{2})$/.exec(meta.id);
    if (m) {
      var made = Date.UTC(+m[1], +m[2] - 1, +m[3], +m[4], +m[5], +m[6]);
      var ageH = (Date.now() - made) / 3600000;
      if (ageH > STALE_HOURS) {
        alertOnce_("stale_" + feed.tag, 12, "Shorts agent: no new video for " + Math.round(ageH) + " hours",
          "GitHub has not made a new video recently. Open https://github.com/" + REPO +
          "/actions and check the latest run (or whether the workflow got disabled).");
      }
    }
  }

  if (props.getProperty("lastId_" + feed.tag) === meta.id) {
    Logger.log(feed.tag + ": nothing new.");
    return;
  }
  var blob = fetch_(base + "video.mp4").getBlob().setName("video.mp4");
  var resource = {
    snippet: {title: meta.title, description: meta.description, tags: meta.tags, categoryId: "27"},
    status: {privacyStatus: PRIVACY, selfDeclaredMadeForKids: false}
  };
  var video = YouTube.Videos.insert(resource, "snippet,status", blob);
  props.setProperty("lastId_" + feed.tag, meta.id);
  var url = "https://youtube.com/watch?v=" + video.id;
  Logger.log(feed.tag + " uploaded: " + url);

  var body = meta.title + "\n\n" + url + "\n\nPrivacy: " + PRIVACY;
  if (meta.social_post) {
    body += "\n\n--- Copy this to LinkedIn / X ---\n" + meta.social_post + "\n" + url;
  }
  notify_("Shorts agent (" + feed.tag + "): video uploaded", body);
}

// Run this ONCE: it creates ONE daily trigger (runs between 7 and 8 AM Pakistan time).
function setup() {
  ScriptApp.getProjectTriggers().forEach(function (t) { ScriptApp.deleteTrigger(t); });
  ScriptApp.newTrigger("checkAndUpload").timeBased().atHour(7).everyDays(1).create();
  notify_("Shorts agent: notifications are on", "You will get an email for every upload, failure, or missing video.");
  Logger.log("Trigger created.");
}
