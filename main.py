"""PyInstaller build entry. Delegates to the canonical entry in app.app_entry."""

from app.app_entry import main

if __name__ == "__main__":
    main()
