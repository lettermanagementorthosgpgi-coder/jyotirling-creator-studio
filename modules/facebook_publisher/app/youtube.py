"""YouTube upload helper. Only the scheduler may call this for approved records."""
import os
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

SCOPES=["https://www.googleapis.com/auth/youtube.upload"]
def youtube_service():
    required=("YOUTUBE_CLIENT_ID","YOUTUBE_CLIENT_SECRET","YOUTUBE_REFRESH_TOKEN")
    missing=[x for x in required if not os.getenv(x)]
    if missing: raise RuntimeError("Missing YouTube server secrets: "+", ".join(missing))
    credentials=Credentials(
      token=None,refresh_token=os.environ["YOUTUBE_REFRESH_TOKEN"],
      token_uri="https://oauth2.googleapis.com/token",
      client_id=os.environ["YOUTUBE_CLIENT_ID"],
      client_secret=os.environ["YOUTUBE_CLIENT_SECRET"],scopes=SCOPES)
    return build("youtube","v3",credentials=credentials,cache_discovery=False)

def upload_video(path, title, description, tags, publish_at=None):
    service=youtube_service()
    status={"privacyStatus":"private"}
    if publish_at: status["publishAt"]=publish_at
    else: status["privacyStatus"]="public"
    body={"snippet":{"title":title[:100],"description":description[:5000],"tags":list(tags or [])[:500],"categoryId":"22"},"status":status}
    media=MediaFileUpload(str(path),mimetype="video/mp4",chunksize=8*1024*1024,resumable=True)
    request=service.videos().insert(part="snippet,status",body=body,media_body=media)
    response=None
    while response is None:
        _,response=request.next_chunk()
    return response["id"]
