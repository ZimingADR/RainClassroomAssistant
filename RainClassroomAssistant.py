import os
import sys

if __name__ == "__main__":
    print("RainClassroomAssistant is now a headless web service.")
    print("Please run `server.py` or use systemd to start the application.")
    print("Example: uvicorn server:app --host 0.0.0.0 --port 8000")
    sys.exit(1)
