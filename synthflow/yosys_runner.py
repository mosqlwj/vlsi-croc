"""Yosys 执行器。

负责调用 Yosys 进程执行综合，捕获日志，处理退出码。
"""

from __future__ import annotations

import subprocess
import shutil
from pathlib import Path
from typing import Optional


class YosysRunner:
    """调用 Yosys 执行综合脚本。

    职责：
    - 检查 yosys 是否可用
    - 执行 yosys -s <script> -l <logfile>
    - 捕获 stdout/stderr
    - 返回执行结果
    """

    def __init__(self, yosys_bin: Optional[str] = None):
        self.yosys_bin = yosys_bin or shutil.which("yosys")
        if self.yosys_bin is None:
            raise FileNotFoundError(
                "yosys not found in PATH. Install Yosys or set yosys_bin explicitly."
            )

    def is_available(self) -> bool:
        """检查 yosys 是否可执行。"""
        try:
            result = subprocess.run(
                [self.yosys_bin, "-V"],
                capture_output=True,
                text=True,
                timeout=10,
            )
            return result.returncode == 0
        except (subprocess.TimeoutExpired, FileNotFoundError):
            return False

    def run(
        self,
        script_path: Path,
        log_path: Path,
        cwd: Optional[Path] = None,
        timeout: int = 3600,
        extra_args: Optional[list[str]] = None,
    ) -> tuple[int, str, str]:
        """执行 Yosys 综合脚本。

        Args:
            script_path: Tcl 脚本路径
            log_path: 日志输出路径
            cwd: 工作目录
            timeout: 超时时间（秒）
            extra_args: 额外命令行参数

        Returns:
            (returncode, stdout, stderr) 元组
        """
        cmd = [self.yosys_bin, "-s", str(script_path), "-l", str(log_path)]
        if extra_args:
            cmd.extend(extra_args)

        working_dir = str(cwd) if cwd else None

        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=working_dir,
        )

        return result.returncode, result.stdout, result.stderr

    def version(self) -> str:
        """返回 Yosys 版本字符串。"""
        result = subprocess.run(
            [self.yosys_bin, "-V"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        return result.stdout.strip() if result.returncode == 0 else "unknown"
