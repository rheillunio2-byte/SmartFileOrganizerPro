"""Smart File Organizer Pro — entry point."""

from ui.main_window import MainWindow
from utils import safe_ops


def main() -> None:
    safe_ops.setup_logging()
    app = MainWindow()
    app.mainloop()


if __name__ == "__main__":
    main()
