import sys


def main():
    # Hidden check used by the automatic builds: convert a disc with no window.
    #   iso2txt --selftest disc.iso out.txt
    if len(sys.argv) == 4 and sys.argv[1] == "--selftest":
        from .core import Survey, convert
        survey = Survey(sys.argv[2])
        convert(survey, sys.argv[3])
        return
    from .app import main as app_main
    app_main()


if __name__ == "__main__":
    main()
