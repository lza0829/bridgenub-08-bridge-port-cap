"""让无论从仓库根还是 backend/ 启动 pytest，都能导入 app 包。"""
import sys
from pathlib import Path

后端根 = Path(__file__).resolve().parent
if str(后端根) not in sys.path:
    sys.path.insert(0, str(后端根))
