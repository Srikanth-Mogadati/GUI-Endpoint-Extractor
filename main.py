"""Application entry point for the Endpoint Extractor desktop app."""

from gui.app import EndpointExtractorApp


# Launch the dashboard-style GUI application.
def main() -> None:
    """Create and start the GUI application."""
    app = EndpointExtractorApp()
    app.mainloop()


# Run the application when executed directly.
if __name__ == "__main__":
    main()
