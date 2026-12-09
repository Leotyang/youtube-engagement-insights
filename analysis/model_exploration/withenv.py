import os, sys
from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".env"))
os.execv(sys.executable, [sys.executable] + sys.argv[1:])
