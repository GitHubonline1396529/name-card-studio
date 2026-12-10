"""Command line interface: serve, batch, export and migrate."""

from __future__ import annotations

import argparse
import contextlib
import logging
import sys
import threading
import webbrowser
from pathlib import Path
from typing import TYPE_CHECKING

from . import config, messages
from .auth.errors import AuthError, AuthNotFound

if TYPE_CHECKING:
    from .auth.store import AuthStore


def build_parser() -> argparse.ArgumentParser:
    """Build the top-level argument parser."""
    parser = argparse.ArgumentParser(
        prog="name-card-studio",
        description=(
            "名片归档：拖图进网页建卡，OCR 文本落盘，"
            "按需批量 LLM 并导出 Excel。"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "示例：\n"
            "  python main.py                    启动 WebUI（默认）\n"
            "  python main.py serve --port 8765  指定端口\n"
            "  python main.py batch              对卡片库批量识别并导出 Excel\n"
            "  python main.py batch --force      忽略已有结果，全部重跑 LLM\n"
            "  python main.py export             只把现有结果导出成 Excel\n"
            "  python main.py migrate            把 input/ 旧照片导入卡片库\n"
            "  python main.py user init-su       初始化管理员 su 的密码\n"
            "  python main.py user create alice  创建普通用户\n"
            "  python main.py user list          查看所有用户\n"
            "  python main.py user unlock alice  解除登录锁定\n"
        ),
    )
    sub = parser.add_subparsers(dest="command")

    serve = sub.add_parser("serve", help="启动 WebUI")
    serve.add_argument(
        "--mode",
        choices=config.WEB_MODES,
        default=None,
        help="访问方式：local / proxy（默认取 config/app.yaml）",
    )
    serve.add_argument(
        "--host",
        default=None,
        help="高级覆盖：直接指定监听地址，优先于 --mode",
    )
    serve.add_argument(
        "--port", type=int, default=config.WEB_PORT, help="端口（默认 8765）"
    )
    serve.add_argument(
        "--no-open", action="store_true", help="不自动打开浏览器"
    )
    serve.add_argument(
        "-v", "--verbose", action="store_true", help="输出调试日志"
    )

    batch = sub.add_parser("batch", help="批量 LLM 识别并导出 Excel")
    batch.add_argument(
        "--provider",
        default=None,
        help="Provider ID 或名称；省略时按 config/providers.yaml 的优先级选择",
    )
    batch.add_argument(
        "--llm",
        default=None,
        help="旧别名：接受 Provider ID、auto 或 off",
    )
    batch.add_argument("--no-llm", action="store_true", help="只用规则")
    batch.add_argument(
        "--force", action="store_true", help="忽略已有结果，全部重跑"
    )
    batch.add_argument(
        "--no-export", action="store_true", help="只识别，不生成 Excel"
    )
    batch.add_argument(
        "-v", "--verbose", action="store_true", help="输出调试日志"
    )

    export = sub.add_parser("export", help="只导出 Excel")
    export.add_argument(
        "-o",
        "--excel",
        type=Path,
        default=config.EXCEL_PATH,
        help="Excel 路径",
    )
    export.add_argument(
        "-v", "--verbose", action="store_true", help="输出调试日志"
    )

    migrate = sub.add_parser("migrate", help="把 input/ 下的旧照片导入卡片库")
    migrate.add_argument(
        "-i",
        "--input",
        type=Path,
        default=config.INPUT_DIR,
        help="旧图片目录",
    )
    migrate.add_argument(
        "-v", "--verbose", action="store_true", help="输出调试日志"
    )

    user = sub.add_parser("user", help="管理登录用户")
    user_sub = user.add_subparsers(dest="user_command")
    user_sub.add_parser("init-su", help="初始化管理员 su 的密码")
    create = user_sub.add_parser("create", help="创建用户")
    create.add_argument("username", help="登录名，创建后不能修改")
    create.add_argument(
        "--role",
        choices=("user", "admin"),
        default="user",
        help="角色（默认普通用户）",
    )
    create.add_argument("--display-name", default="", help="显示名")
    user_sub.add_parser("list", help="列出所有用户")
    reset = user_sub.add_parser("reset-password", help="重置某个用户的密码")
    reset.add_argument("username", help="登录名")
    unlock = user_sub.add_parser("unlock", help="解除登录锁定")
    unlock.add_argument(
        "username", nargs="?", help="登录名；解除该账号的登录锁定"
    )
    unlock.add_argument(
        "--ip", dest="client", default=None, help="来源地址；解除该来源的锁定"
    )
    unlock.add_argument("--all", action="store_true", help="清空全部登录锁定")

    return parser


def _setup_logging(verbose: bool) -> None:
    """Configure root logging for the CLI."""
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.WARNING,
        format="%(levelname)s %(name)s: %(message)s",
    )
    if not verbose:
        logging.getLogger("RapidOCR").setLevel(logging.WARNING)


def cmd_serve(args: argparse.Namespace) -> int:
    """Start the FastAPI WebUI with uvicorn."""
    import uvicorn

    from .auth.store import AuthStore
    from .web import create_app
    from .web.runtime import RUNTIME, is_loopback_host

    if not AuthStore().has_su():
        print(messages.AUTH_SU_NOT_INITIALIZED)
        return 2
    mode = args.mode or config.APP_CONFIG.web.mode
    if args.host:
        host = args.host
        source = "cli"
    else:
        host = config.bind_host_for_mode(mode)
        source = "config"
    loopback = is_loopback_host(host)
    wildcard = host in config.ANY_HOSTS
    # A wildcard bind is needed for the WebUI switch: it covers loopback for
    # `su` and every LAN address at the same time. A specific non-loopback
    # address cannot reach loopback, so broadcast stays on and cannot toggle.
    lan_available = not loopback
    lan_enabled = lan_available and not wildcard
    can_toggle = wildcard
    RUNTIME.configure(
        host=host,
        port=args.port,
        mode=mode,
        source=source,
        lan_available=lan_available,
        lan_enabled=lan_enabled,
        can_toggle=can_toggle,
    )
    label = (
        "自定义监听地址"
        if args.host
        else config.WEB_MODE_LABELS.get(mode, mode)
    )
    print(f"运行模式：{label}（监听 {host}:{args.port}）")
    proxies = config.APP_CONFIG.web.trusted_proxies
    if "*" in {item.strip() for item in proxies.split(",")} and not loopback:
        print(
            "警告：web.trusted_proxies 包含 *，客户端可以伪造来源地址；"
            "请只在端口仅由受信代理访问时使用。"
        )
    if wildcard:
        print(
            "局域网广播已关闭（默认拒绝非本机请求）。请在本机以 su 登录，"
            "然后在「应用配置」里开启；每次启动都需要重新开启。"
        )
    elif lan_available:
        print(
            "已绑定自定义监听地址，局域网广播始终开启，页面不能关闭；"
            "登录凭据会以明文经过网络，请只在可信内网使用。"
        )
        from .core.network import share_urls

        for share_url in share_urls(args.port):
            print(f"  局域网地址：{share_url}")
    else:
        print("局域网广播不可用：当前只监听回环地址。")
        if mode == "proxy":
            print(
                "反向代理模式只监听回环地址：请让 Caddy 或隧道转发到 "
                f"http://127.0.0.1:{args.port}/，不要把该端口直接暴露到公网。"
            )
    display_host = "127.0.0.1" if host in config.ANY_HOSTS else host
    url = f"http://{display_host}:{args.port}/"
    print(f"名片归档 WebUI：{url}")
    print("按 Ctrl+C 停止。")
    if config.WEB_AUTO_OPEN and not args.no_open:
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    uvicorn.run(
        create_app(),
        host=host,
        port=args.port,
        log_level="info",
        proxy_headers=True,
        forwarded_allow_ips=config.APP_CONFIG.web.trusted_proxies,
    )
    return 0


def cmd_batch(args: argparse.Namespace) -> int:
    """Run the batch extraction and optionally export Excel."""
    from .services.card_service import CardService
    from .storage.card_store import CardStore

    service = CardService(CardStore())
    selected = args.provider or args.llm
    use_llm = not args.no_llm and selected != "off"
    provider = None if selected in (None, "off", "auto") else selected

    last = {"key": ""}

    def progress(payload: dict) -> None:
        stage = payload.get("stage", "")
        done = payload.get("done", 0)
        total = payload.get("total", 0)
        key = f"{stage}:{done}:{total}"
        if key == last["key"]:
            return
        last["key"] = key
        stage_cn = {
            "ocr": "识别文字",
            "llm": "抽取字段",
            "export": "导出",
        }.get(stage, stage)
        suffix = f" {done}/{total}" if total else ""
        print(f"  {stage_cn}{suffix}", end="\r", flush=True)

    print("开始批量识别（增量）。加 --force 可全部重跑。")
    try:
        summary = service.batch_extract(
            force=args.force,
            provider=provider,
            use_llm=use_llm,
            export=not args.no_export,
            progress=progress,
        )
    finally:
        service.local_servers.stop_all()
    print(" " * 60, end="\r")
    print("─" * 52)
    print(
        f"卡片 {summary['cards_total']} 张 | "
        f"本次处理 {summary['processed']} 张 | "
        f"失败 {summary['failed']} | "
        f"单面 {summary['single_image']} | "
        f"已复核 {summary['skipped_reviewed']}"
    )
    print(f"LLM：{summary['llm']}")
    if summary["exported"]:
        print(f"Excel：{summary['exported']}")
    if summary["export_error"]:
        print(f"导出失败：{summary['export_error']}")
    for err in summary["errors"][:10]:
        print(f"  - {err}")
    return 1 if summary["failed"] or summary["export_error"] else 0


def cmd_export(args: argparse.Namespace) -> int:
    """Export the current card library to an Excel workbook."""
    from . import exporter

    path = exporter.export_cards(path=args.excel)
    print(f"Excel：{path}")
    return 0


def cmd_migrate(args: argparse.Namespace) -> int:
    """Import loose images from an input directory into the card library."""
    from .services.card_service import CardService
    from .storage.card_store import CardStore

    service = CardService(CardStore())

    def progress(payload: dict) -> None:
        done = payload.get("done", 0)
        total = payload.get("total", 0)
        print(
            f"  导入 {done}/{total} {payload.get('message', '')}",
            end="\r",
            flush=True,
        )

    stats = service.import_loose_images(args.input, progress=progress)
    print(" " * 60, end="\r")
    print("─" * 52)
    print(
        f"新建 {stats['created']} 张 | "
        f"复用旧 OCR {stats['reused_ocr']} 张 | "
        f"跳过 {stats['skipped']} | 失败 {stats['failed']}"
    )
    for err in stats["errors"][:10]:
        print(f"  - {err}")
    if stats["created"]:
        print("打开 python main.py，把背面照片拖到对应卡片上即可。")
    return 0 if not stats["failed"] else 1


def _prompt_password(confirm: bool = True) -> str:
    """Read a password from the terminal, optionally asking twice.

    Args:
        confirm: Whether to ask for the password again and compare.

    Returns:
        The confirmed plain-text password.

    Raises:
        RuntimeError: If the password is empty or the two inputs differ.
    """
    from getpass import getpass

    first = getpass("密码：")
    if not first:
        raise RuntimeError(messages.AUTH_PASSWORD_EMPTY)
    if confirm and first != getpass("再输一次："):
        raise RuntimeError(messages.AUTH_PASSWORD_MISMATCH)
    return first


def cmd_user(args: argparse.Namespace) -> int:
    """Create accounts and manage passwords from the command line."""
    from .auth.store import AuthStore

    action = args.user_command
    if not action:
        print(
            "用法：python main.py user "
            "{init-su|create|list|reset-password|unlock}"
        )
        return 2
    store = AuthStore()

    if action == "init-su":
        if store.has_su():
            print(messages.AUTH_SU_EXISTS)
            return 1
        store.create_user(
            "su",
            _prompt_password(),
            role="su",
            must_change_password=False,
        )
        print(messages.AUTH_SU_READY)
        return 0

    if action == "create":
        user = store.create_user(
            args.username,
            _prompt_password(),
            role=args.role,
            display_name=args.display_name,
            must_change_password=True,
        )
        print(messages.AUTH_USER_CREATED.format(username=user.username))
        return 0

    if action == "list":
        users = store.list_users()
        if not users:
            print(messages.AUTH_USERS_EMPTY)
            return 0
        for user in users:
            role = messages.ROLE_LABELS.get(user.role, user.role)
            state = "启用" if user.is_active else "禁用"
            change = "需要" if user.must_change_password else "否"
            print(
                f"{user.username}\t{role}\t{state}\t"
                f"首次改密：{change}\t{user.created_at}"
            )
        return 0

    if action == "reset-password":
        user = store.get_user_by_username(args.username)
        store.set_password(user.id, _prompt_password(), must_change=True)
        print(messages.AUTH_PASSWORD_RESET.format(username=user.username))
        return 0

    if action == "unlock":
        return _unlock(store, args)

    return 2


def _unlock(store: AuthStore, args: argparse.Namespace) -> int:
    """Clear persisted login throttles from the command line.

    Args:
        store: Account store that owns the shared database.
        args: Parsed `user unlock` arguments.

    Returns:
        Process exit code.
    """
    modes = sum((bool(args.username), bool(args.client), bool(args.all)))
    if modes != 1:
        print(messages.AUTH_UNLOCK_USAGE)
        return 2
    if args.all:
        removed = store.delete_all_login_failures()
        if removed:
            print(messages.AUTH_UNLOCK_ALL.format(count=removed))
        else:
            print(messages.AUTH_UNLOCK_NONE)
        return 0
    if args.client:
        client = args.client.strip()
        removed = store.delete_login_failures_by_client(client)
        if removed:
            print(messages.AUTH_UNLOCK_IP.format(client=client, count=removed))
        else:
            print(messages.AUTH_UNLOCK_NONE)
        return 0
    try:
        user = store.get_user_by_username(args.username)
    except AuthNotFound:
        print(
            messages.AUTH_UNLOCK_NOT_FOUND.format(
                username=(args.username or "").strip()
            )
        )
        return 1
    removed = store.delete_login_failures_by_username(user.username)
    if removed:
        print(
            messages.AUTH_UNLOCK_USER.format(
                username=user.username, count=removed
            )
        )
    else:
        print(messages.AUTH_UNLOCK_NONE)
    return 0


def main(argv: list[str] | None = None) -> int:
    """Parse arguments and dispatch to the matching command."""
    for stream in (sys.stdout, sys.stderr):
        with contextlib.suppress(Exception):
            stream.reconfigure(encoding="utf-8")

    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.command:
        base = list(sys.argv[1:] if argv is None else argv)
        args = parser.parse_args([*base, "serve"])
    _setup_logging(getattr(args, "verbose", False))
    config.ensure_config_files()
    config.ensure_dirs()

    handlers = {
        "serve": cmd_serve,
        "batch": cmd_batch,
        "export": cmd_export,
        "migrate": cmd_migrate,
        "user": cmd_user,
    }
    try:
        return handlers[args.command](args)
    except (RuntimeError, AuthError) as exc:
        print(f"错误：{exc}")
        return 2
    except KeyboardInterrupt:
        print("\n已中断。")
        return 130
