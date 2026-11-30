"""Make the clips the bot uploaded public: run the "publish" workflow, or `python publish.py`.

Needs a YouTube login that may change videos (scope https://www.googleapis.com/auth/youtube): the upload-only login
can create videos but not change their visibility.
"""
import requests

import clippa

API = "https://www.googleapis.com/youtube/v3/videos"
MUTABLE = ("privacyStatus", "embeddable", "license", "publicStatsViewable", "selfDeclaredMadeForKids")


def video_ids(seen):
    """YouTube ids of the clips the bot posted."""
    return [s["youtube"].rsplit("/", 1)[-1] for s in seen if str(s.get("youtube", "")).startswith("https://youtube.com/shorts/")]


def public_status(status):
    """What to send back: the settings YouTube gave us (an update replaces the ones left out), visibility public.
    Read-only fields and a scheduled publish date are dropped."""
    return {**{k: v for k, v in status.items() if k in MUTABLE}, "privacyStatus": "public"}


def main():
    auth = {"Authorization": "Bearer " + clippa.youtube_token()}
    ids = video_ids(clippa.load(clippa.DATA / "seen.json", []))
    try:
        found = []
        for i in range(0, len(ids), 50):
            found += clippa.ok(requests.get(API, params={"part": "status", "id": ",".join(ids[i:i + 50])},
                                            headers=auth, timeout=30)).json()["items"]
        for v in found:
            if v["status"]["privacyStatus"] == "private":
                clippa.ok(requests.put(API, params={"part": "status"}, headers=auth, timeout=30,
                                       json={"id": v["id"], "status": public_status(v["status"])}))
                print("public: https://youtube.com/shorts/" + v["id"])
            else:
                print(f"left as it is ({v['status']['privacyStatus']}): https://youtube.com/shorts/{v['id']}")
    except RuntimeError as e:
        if "403" in str(e):
            raise SystemExit("YouTube refused: this login may upload but not change videos. Redo the OAuth Playground "
                             "step with the scope https://www.googleapis.com/auth/youtube and update YT_REFRESH_TOKEN.")
        raise
    print(f"{len(found)} of {len(ids)} posted clips found on YouTube")


if __name__ == "__main__":
    main()
