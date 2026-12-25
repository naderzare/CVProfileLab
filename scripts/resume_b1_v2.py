"""Compatibility entry point for the second standalone B1 helper."""

if __package__:
    from .resume_b1 import main
else:
    from resume_b1 import main

if __name__ == "__main__":
    raise SystemExit(main())
