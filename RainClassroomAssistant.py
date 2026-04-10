import argparse
import sys
import time

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="RainClassroom Headless Assistant")
    parser.add_argument("--webui", action="store_true", help="Start the FastAPI Web UI")
    parser.add_argument(
        "--port", type=int, default=8000, help="Port for the Web UI (default: 8000)"
    )
    args = parser.parse_args()

    if args.webui:
        import uvicorn

        print(f"Starting RainClassroomAssistant Web UI on port {args.port}...")
        # Enforce 1 worker for memory optimization
        uvicorn.run("server:app", host="0.0.0.0", port=args.port, workers=1)
    else:
        print("Starting RainClassroomAssistant in CLI mode...")
        from Scripts.HeadlessUI import HeadlessUI

        ui = HeadlessUI()

        status, user_info = ui.check_login()
        if status:
            ui.add_message(f"Auto-login successful: {user_info.get('name')}", 0)
            ui.active()

            try:
                # Keep main thread alive
                while True:
                    time.sleep(1)
            except KeyboardInterrupt:
                print("\nShutting down monitor...")
                ui.deactive()
                sys.exit(0)
        else:
            ui.add_message(
                "Auto-login failed. Please ensure your config/sessionid is valid.", 0
            )
            print(
                "Hint: You can start the Web UI using `--webui` to configure your sessionid easily."
            )
            sys.exit(1)
