"""Run both live examples on the local model without changing committed snapshots."""
from scout.cli import main


if __name__ == "__main__":
    main(["Data Analyst, Bangalore", "--local", "--out", "runs/bangalore"])
    main(["Engineer, Texas", "--local", "--answer", "Software Engineer",
          "--answer", "Houston, TX", "--out", "runs/houston"])
