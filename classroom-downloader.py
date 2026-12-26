import os.path
import json
from pathlib import Path
import re
import io

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload
from googleapiclient.errors import HttpError
from google.auth.exceptions import RefreshError

SCOPES = [
    "https://www.googleapis.com/auth/classroom.courses.readonly",
    "https://www.googleapis.com/auth/classroom.topics.readonly",
    "https://www.googleapis.com/auth/classroom.announcements.readonly",
    "https://www.googleapis.com/auth/classroom.courseworkmaterials.readonly",
    "https://www.googleapis.com/auth/classroom.student-submissions.me.readonly",
    "https://www.googleapis.com/auth/drive.readonly"
]

def main():
    creds = None

    # Check for token.json. If not existing, create it. Else, open it.
    if os.path.exists("token.json"):
        creds = Credentials.from_authorized_user_file("token.json", SCOPES)

    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
        except RefreshError:
            creds = None

    if not creds or not creds.valid:
        flow = InstalledAppFlow.from_client_secrets_file(
            "credentials.json", SCOPES
        )
        creds = flow.run_local_server(port=0)

        with open("token.json", "w") as token:
            token.write(creds.to_json())

    try:
        service = build("classroom", "v1", credentials=creds)

        courses = []
        page_token = None

        while True:
            results = (service.courses().list().execute())
            courses.extend(results.get("courses", []))

            page_token = results.get("nextPageToken")

            if not page_token:
                break

        # results = service.courses().list().execute()
        # courses = results.get("courses", [])

        if not courses:
            print("No courses found.")
            return

        print("Courses:")
        for i, course in enumerate(courses):
            print(f"[{i}] {course["name"]}")

        choice = int(input())
        course = courses[choice]["id"] # Course ID
        course_name = courses[choice]["name"]

        # Make directory
        base_dir = Path(f"{course_name}")
        base_dir.mkdir(parents=True, exist_ok=True)
    
        topics = service.courses().topics().list(courseId=course).execute().get("topic", [])

        topic_map = {t["topicId"]: t["name"] for t in topics}

        if topics:
            for t in topic_map.keys():
                t_name = topic_map[t]
                t_name = re.sub(r'[<>:"/\\|?*]', " -", t_name).strip()
                t_name = re.sub(r"\s{2,}", " ", t_name)
                topic_map[t] = t_name
                t_path = base_dir / t_name
                t_path.mkdir(parents=True, exist_ok=True)

        announcements = service.courses().announcements().list(courseId=course).execute().get("announcements", [])
        materials = service.courses().courseWorkMaterials().list(courseId=course).execute().get("courseWorkMaterial", [])
        work = service.courses().courseWork().list(courseId=course).execute().get("courseWork", [])

        # for a in announcements:
        #     print(a.get("materials", []))

        for m in materials:
            m_title = m["title"]
            m_topic = m.get("topicId", [])

            if m_topic:
                m_path = base_dir / topic_map[m_topic]
                if not m_path.exists():
                    m_path.mkdir(parents=True, exist_ok=True)
            else:
                m_path = base_dir

            file_ids = []
            if "materials" in m:
                for item in m["materials"]:
                    if "driveFile" in item:
                        drive_file = item["driveFile"]
                        if "driveFile" in drive_file:
                            file_id = drive_file["driveFile"].get("id")
                            file_ids.append(file_id)

            drive_service = build("drive", "v3", credentials=creds)

            for f_id in file_ids:
                file_metadata = (drive_service.files().get(fileId=f_id, fields="name, mimeType").execute())
                print(file_metadata)
                file_name = file_metadata.get("name", "unknown")
                mime_type = file_metadata.get("mimeType", "")

                if mime_type == "application/pdf":
                    request = drive_service.files().get_media(fileId=f_id)

                    if not file_name.lower().endswith(".pdf"):
                        file_name += ".pdf"

                    file = io.BytesIO()
                    downloader = MediaIoBaseDownload(file, request)

                    done = False
                    print(f"---{m_title}---")
                    while not done:
                        status, done = downloader.next_chunk()
                        print(f"Download {int(status.progress() * 100)}.")

                    with open(m_path / file_name, "wb") as f:
                        f.write(file.getbuffer()) 


        # for m in materials:
        #     print(m.get("materials", []))

        
    except HttpError as error:
        print(f"An error occurred: {error}")


if __name__ == "__main__":
    main()