"""User-facing backend messages, kept in one place for easier review.

These strings are intentionally Chinese: they are shown to end users in the
WebUI or CLI. Identifiers and docstrings stay English.
"""

from __future__ import annotations

CARD_ID_INVALID = "卡片 ID 不合法"
CARD_NOT_FOUND = "卡片不存在"
CARD_DELETE_FORBIDDEN = "只能删除自己创建的卡片或重复卡，请联系管理员"
META_NOT_OBJECT = "meta 不是对象"
META_JSON_CORRUPT = "meta.json 损坏：{error}"
UNSUPPORTED_IMAGE = "坏文件"
EMPTY_FILE = "空文件"
IMAGE_TOO_LARGE = "单张图片超过 {limit} MB"
IMAGE_UNREADABLE = "不是可识别的图片：{error}"
IMAGE_FORMAT_UNSUPPORTED = "不支持的图片格式：{fmt}"
NO_IMAGES_RECEIVED = "没有收到图片"
IMAGES_ACROSS_CARDS = "这些图片分别属于不同的卡片，请分开上传"
CARD_ALREADY_EXISTS = "同一张卡片已存在"
IMAGE_ALREADY_OWNED = "这张图已经属于另一张卡片"
IMAGE_ID_INVALID = "图片 ID 不合法"
IMAGE_NOT_FOUND = "图片不存在"
LAST_IMAGE_CANNOT_DELETE = "只剩一张图时不能直接删除，请删整张卡片"
IMAGE_PATH_ESCAPE = "图片路径越界"
QR_NOT_FOUND = "这张名片没有可展示的微信二维码"

LANGUAGE_LABELS = {"zh": "中文", "en": "英文"}
LANGUAGE_OTHER = "其他语言"
LANGUAGE_VALUE_REPLACED = (
    "{field}原为{source}，已按当前语言「{target}」优先改为「{value}」，请核对"
)
LANGUAGE_VALUE_MISMATCH = "{field}为{source}，当前语言为{target}，请确认"
LANGUAGE_CANDIDATES_AMBIGUOUS = (
    "{field}同时存在{target}与{source}写法，未能自动确定，请核对"
)

RELATIONSHIP_BODY_INVALID = "跟进状态请求格式不正确"
RELATIONSHIP_NO_FIELDS = "没有可更新的跟进字段"
RELATIONSHIP_FIELD_INVALID = "不支持的跟进字段：{field}"
RELATIONSHIP_VALUE_INVALID = "跟进状态取值不合法：{value}"
WECHAT_MARK_VALUE_INVALID = "微信联系状态取值不合法：{value}"
WECHAT_MARK_BODY_INVALID = "微信联系状态请求格式不正确"
COOPERATOR_BODY_INVALID = "合作业务员请求格式不正确"
COOPERATOR_NOT_FOUND = "合作业务员不存在：{username}"
COOPERATOR_INACTIVE = "合作业务员已停用，不能指派：{username}"
COOPERATOR_FORBIDDEN = "只有卡片上传者或管理员可以修改合作业务员"

FIELD_BODY_INVALID = "字段更新请求格式不正确"
FIELD_NO_ENTRIES = "这张卡片还没有可编辑的识别字段"
FIELD_ENTRIES_MISMATCH = "字段条目数量与卡片不一致，请刷新后重试"
FIELD_UNKNOWN = "不支持的字段：{field}"
FIELD_VALUE_INVALID = "字段 {field} 的值必须是文本"
CARD_REVIEWED_LOCKED = "这张卡片已复核，请先切换为未复核再修改"
REVIEW_BODY_INVALID = "复核状态请求格式不正确"
REVIEW_WITHOUT_FIELDS = "还没有识别字段，不能标记为已复核"
CARD_REVIEWED_CANNOT_OCR = "这张卡片已复核，请先切换为未复核再重新识别"

TOO_MANY_IMAGES_ONCE = "一张卡最多 {limit} 张，请一张卡一次"
TOO_MANY_IMAGES_ON_CARD = "一张卡最多 {limit} 张图"
TOO_MANY_IMAGES_ROOM = "这张卡还能再放 {room} 张，请少选几张"
UPLOAD_TOO_MANY_ONCE = "一次最多 {limit} 张，请一张卡一次"

OCR_RUNNING_CANNOT_DELETE = "这张卡正在识别文字，稍等一下再删"
CARD_HAS_NO_IMAGES = "这张卡片还没有图片"
BATCH_RUNNING = "已有批量任务在运行，请等它结束"
JOB_NOT_FOUND = "任务不存在"
NO_EXCEL_YET = "还没有导出过 Excel，请到「数据视图」点「导出 Excel」"

FRONTEND_MISSING = "前端文件缺失"
SERVER_ERROR = "服务器错误：{error}"
SETTINGS_BODY_INVALID = "配置请求格式不正确"
SETTINGS_HOST_INVALID = "监听地址不能为空"
SETTINGS_MODE_INVALID = "运行模式必须是 local 或 proxy"
SETTINGS_PORT_INVALID = "端口必须是 1 到 65535 的整数"
SETTINGS_UPLOAD_MAX_SIDE_INVALID = "图片最长边必须是 0 到 6000 的整数"
SETTINGS_UPLOAD_QUALITY_INVALID = "JPEG 质量必须是 0.4 到 1.0 之间的数字"
SETTINGS_NETWORK_SU_ONLY = "只有系统管理员可以修改网络模式"
SETTINGS_SHARE_URL_INVALID = "只能为当前检测到的局域网地址生成二维码"
SETTINGS_BROADCAST_BODY_INVALID = "局域网广播请求格式不正确"
SETTINGS_BROADCAST_UNAVAILABLE = "当前进程只监听回环地址，无法开启局域网广播"
SETTINGS_BROADCAST_CUSTOM_HOST = (
    "当前使用自定义监听地址，不能从页面关闭局域网广播"
)
LAN_BROADCAST_DISABLED = "局域网广播已关闭，请在本机重新开启"
SETTINGS_BOOLEAN_INVALID = "布尔配置项必须是 true 或 false"
SETTINGS_THEME_INVALID = "主题必须是 light、dark 或 auto"
SETTINGS_LANGUAGE_INVALID = "语言只能使用小写字母、数字、下划线与连字符"
SETTINGS_SESSION_TTL_INVALID = "登录有效期必须是 1 到 720 的整数"
SETTINGS_COOKIE_NAME_INVALID = (
    "Cookie 名称只能包含字母、数字、下划线、点与连字符"
)
SETTINGS_SAVE_FAILED = "保存配置失败：{error}"

LLM_NOT_CONFIGURED = (
    "没有可用的模型配置，请到「模型配置」添加 Provider，或启用本地 llama.cpp。"
)
NO_OCR_TEXT = "没有可用的 OCR 文本"
MISSING_IMAGE_RESULT = "仅有单面图片，背面信息可能缺失"
LLM_NOT_RETURNED = "LLM 未返回结果，已用启发式字段，下次批量会重试"
LLM_FALLBACK_REASON = "{reason}；已用启发式字段，下次批量会重试"
LLM_ALL_PROVIDERS_FAILED = "所有候选 Provider 均不可用：{reason}"

PROVIDER_NOT_FOUND = "模型配置不存在"
PROVIDER_NAME_REQUIRED = "Provider 名称不能为空"
PROVIDER_CONFIG_CORRUPT = "模型配置文件损坏：{path}"
PROVIDER_CONFIG_SAVE_FAILED = "模型配置保存失败：{error}"
PROVIDER_CONFIG_READ_FAILED = "配置文件读取失败：{path}：{error}"
PROVIDER_CONFIG_TOP_LEVEL = "配置文件顶层必须是对象：{path}"
PROVIDER_LIST_INVALID = "providers 必须是数组：{path}"
PROVIDER_ENTRY_INVALID = "第 {index} 个 Provider 无效：{error}"
PROVIDER_ID_DUPLICATE = "Provider ID 重复：{id}"
PROVIDER_ID_EXISTS = "Provider ID 已存在：{id}"
PROVIDER_ID_INVALID = "Provider ID 需要包含英文字母或数字，例如 deepseek"
PROVIDER_NAME_DUPLICATE = "已存在同名 Provider「{name}」，请换一个名称"
PROVIDER_ENDPOINT_DUPLICATE = (
    "与 Provider「{name}」的接口、模型和 API Key 完全相同"
)
PROVIDER_LOCAL_DUPLICATE = "与 Provider「{name}」的监听地址和模型文件完全相同"
PROVIDER_ORDER_INVALID = "Provider 顺序列表不完整"
PROVIDER_KEY_MISSING = "这个 Provider 没有明文密钥"
PROVIDER_KEY_EMPTY = "API Key 不能为空"
PROVIDER_KEY_SET_FAILED = "保存 API Key 失败：{error}"
PROVIDER_KEY_DECRYPT_FAILED = "无法解密 API Key，请重新输入"
PROVIDER_ENCRYPTION_UNAVAILABLE = "当前环境无法加密 API Key"
PROVIDER_NO_MODELS = "没有获取到模型列表，请手动填写模型名"
PROVIDER_MODELS_FAILED = "获取模型列表失败：{error}"
PROVIDER_BASE_URL_REQUIRED = "请先填写 Base URL"
PROVIDER_EXTRA_BODY_INVALID = "extra_body 不是有效 JSON：{error}"
PROVIDER_LOCAL_NOT_FOUND = "本地 llama.cpp 配置不存在"
PROVIDER_LOCAL_CATALOG_FAILED = "读取本地模型目录失败：{error}"
PROVIDER_BATCH_PROVIDER_INVALID = "指定的模型配置不可用：{error}"
PROVIDER_AUTH_ERROR = "鉴权失败({status})，请检查「{provider}」的 API Key"
PROVIDER_BALANCE_ERROR = "{provider} 余额不足或额度耗尽({status})"
PROVIDER_MODEL_ERROR = "模型不可用({status})，请检查「{provider}」的模型配置"
PROVIDER_TRY_NEXT = "{reason}；尝试下一个 Provider"

LOCAL_SERVER_EXE_MISSING = (
    "找不到 llama-server（{exe}）。请安装或填写正确路径。"
)
LOCAL_SERVER_MODEL_MISSING = "未配置本地 GGUF 模型路径。"
LOCAL_SERVER_MODEL_NOT_FOUND = "本地模型文件不存在：{path}"
LOCAL_SERVER_PORT_BUSY = "端口 {port} 已被其他程序占用。"
LOCAL_SERVER_AUTOSTART_OFF = "本地服务未运行，且未允许自动启动。"
LOCAL_SERVER_EXTERNAL_STOP = "该 llama.cpp 由其他程序启动，不能从这里停止。"
LOCAL_SERVER_START_FAILED = "启动 llama-server 失败：{error}"
LOCAL_SERVER_EXITED = "llama-server 启动后立即退出。日志：{path}\n{tail}"
LOCAL_SERVER_TIMEOUT = (
    "等待本地模型就绪超时（{seconds:.0f}s）。日志：{path}\n{tail}"
)
AUTH_SU_NOT_INITIALIZED = (
    "还没有初始化管理员 su，请先运行：python main.py user init-su"
)
AUTH_SU_EXISTS = "su 已存在，不能重复初始化"
AUTH_USERNAME_INVALID = (
    "用户名只能使用小写字母、数字、下划线和短横线，以字母开头，2 到 32 位"
)
AUTH_USERNAME_TAKEN = "用户名已存在：{username}"
AUTH_USER_NOT_FOUND = "用户不存在"
AUTH_DISPLAY_NAME_TOO_LONG = "显示名不能超过 {length} 个字符"
AUTH_PASSWORD_TOO_SHORT = "密码至少 {length} 位"
AUTH_PASSWORD_TOO_LONG = "密码不能超过 {length} 位"
AUTH_PASSWORD_EMPTY = "密码不能为空"
AUTH_PASSWORD_MISMATCH = "两次输入的密码不一致"
AUTH_ROLE_INVALID = "角色不合法：{role}"
AUTH_CREDENTIALS_INVALID = "用户名或密码错误"
AUTH_CURRENT_PASSWORD_INVALID = "当前密码不正确"
AUTH_USER_DISABLED = "账号已被禁用，请联系管理员"
AUTH_SU_PROTECTED = "su 不能被禁用、删除或降级"
AUTH_SESSION_INVALID = "登录已失效，请重新登录"
AUTH_FORBIDDEN = "没有权限执行这个操作"
AUTH_USER_CREATED = "已创建用户 {username}，首次登录需要修改密码"
AUTH_USER_ROLE_CHANGED = "已把 {username} 的角色改为 {role}"
AUTH_PASSWORD_RESET = "已重置 {username} 的密码，下次登录需要修改"
AUTH_PASSWORD_CHANGED = "密码已修改"
AUTH_SU_READY = "su 已初始化，现在可以启动服务"
AUTH_USERS_EMPTY = "还没有任何用户"
AUTH_LOGIN_BODY_INVALID = "登录请求格式不正确"
AUTH_LOGIN_RATE_LIMITED = "尝试次数过多，请 {seconds} 秒后再试"
AUTH_UNLOCK_USER = "已解除 {username} 的登录锁定（{count} 条记录）"
AUTH_UNLOCK_IP = "已解除来源 {client} 的登录锁定（{count} 条记录）"
AUTH_UNLOCK_ALL = "已清空全部登录锁定（{count} 条记录）"
AUTH_UNLOCK_NONE = "没有需要解除的登录锁定"
AUTH_UNLOCK_NOT_FOUND = "用户不存在：{username}"
AUTH_UNLOCK_USAGE = "用法：python main.py user unlock 登录名|--ip 地址|--all"
AUTH_PASSWORD_BODY_INVALID = "密码请求格式不正确"
AUTH_CSRF_INVALID = "请求校验失败，请刷新页面后重试"
AUTH_PASSWORD_CHANGE_REQUIRED = "首次登录需要先修改密码"
AUTH_LOGGED_OUT = "已退出登录"
AUTH_USER_BODY_INVALID = "用户信息请求格式不正确"
AUTH_USER_DELETED = "已停用用户 {username}，历史数据保留"
ROLE_LABELS = {"su": "系统管理员", "admin": "管理员", "user": "普通用户"}

LOCAL_SERVER_NOT_LOCAL = "这个 Provider 不是本地 llama.cpp。"
LOCAL_SERVER_ALREADY_RUNNING = "本地服务已经在运行。"
LOCAL_SERVER_BUSY = "批量任务正在使用这个本地服务，暂时不能停止。"
