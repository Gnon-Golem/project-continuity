"""兼容既有台账中的命令，所有参数交给 Project Continuity 的现行入口。"""

from continuity import main

if __name__ == "__main__":
    raise SystemExit(main())
