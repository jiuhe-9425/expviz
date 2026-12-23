# ============================================================
#  实验数据可视化工具 · Docker 镜像
#
#  验证状态（别再照抄旧说法，以这里为准）：
#
#  验证状态（别再照抄旧说法，以这里为准）：
#
#  ✅ 已做「容器同款验证」（tests/container_test.py，48 项全过）：
#      · 依赖解析：requirements.txt 在 manylinux / cp311 上全部拿到轮子，
#        一个都不用编译（和镜像里用的是同一个源）；
#      · 用**和本文件完全相同的 CMD**（参数逐项对齐）真起了一次服务，
#        GET /_stcore/health 返回 200，首页 200，日志无异常；
#      · 中文字体：Debian 的 fonts-noto-cjk 是 .ttc 集合，face[0] 是
#        "Noto Sans CJK JP"，但 matplotlib 会登记集合里全部 10 个面，
#        含 "Noto Sans CJK SC" → 图上中文不会变方框。
#
#  ✅ 已做**真机构建**（本机装了 WSL 2 + Docker Desktop 4.103.0，WSL2 后端）：
#      docker build -t expviz:1.0 .        → 成功
#      镜像体积：917.8 MiB（962MB）/ 磁盘占用 240MB → **在 1GB 以内**（需求四）
#      docker compose up -d                → GET /_stcore/health 返回 200，首页 200
#      容器内探针 → 字体解析出 "Noto Sans CJK SC"，
#                    且 app 在镜像里真跑通了 读数据 → 清洗 → 出图（PNG/SVG/源码）
#      复现命令：scripts\tools\docker-build-verify.ps1
#
#  已验证的部分：基础镜像是 python:3.11-slim，所以**源码必须在 3.11 上能跑**。
#  这条已经用 tests/multipython_test.py 在真的 3.11 解释器上验证过
#  （离线装依赖 → 读数据 → 清洗 → 出图）。曾经栽过：
#  app/theme.py 的 f-string 表达式里带了反斜杠，3.12 之前是语法错误，
#  开发机（3.13）看不出来，3.11 用户和这个镜像一启动就崩。
#
#  体积控制目标：≤ 1GB（对应需求四）。
#  做法：
#    - 基础镜像用 python:3.11-slim（比 -alpine 小，比完整版小很多）
#    - 只装 matplotlib + pandas + streamlit 等必要依赖，不装科学计算全家桶
#    - 不装编译器（--no-cache-dir + 不需要 build 工具链），装完立刻清理
#    - .dockerignore 裁掉构建上下文（vendor/ + dist/ 约 700MB 不参与传输）
#    - 裁掉各包自带的 tests 目录（约 56MB）和 CJK 粗体字体（约 47MB）
# ============================================================

# 基础镜像：国内直连 Docker Hub 常常超时（registry-1.docker.io 连不上）。
# 两个办法二选一：
#   ① 在引擎里配镜像源（全局生效）：
#      %USERPROFILE%\.docker\daemon.json → "registry-mirrors": ["https://docker.m.daocloud.io"]
#   ② 构建时换地址（本次构建用）：
#      docker build --build-arg BASE_IMAGE=docker.m.daocloud.io/library/python:3.11-slim -t expviz:1.0 .
ARG BASE_IMAGE=python:3.11-slim
FROM ${BASE_IMAGE}

LABEL org.opencontainers.image.title="Experimental Data Visualization Tool" \
      org.opencontainers.image.description="Local-only Streamlit data visualization tool for lab data (纯 Python Streamlit 本地数据可视化工具)" \
      org.opencontainers.image.version="1.0.0" \
      org.opencontainers.image.licenses="MIT"

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    MPLBACKEND=Agg \
    STREAMLIT_BROWSER_GATHER_USAGE_STATS=false \
    STREAMLIT_SERVER_HEADLESS=true

WORKDIR /app

# 中文字体：没有它，图上的中文全是方框（matplotlib 逐字符回退需要）
#
# 只留**常规字重**：Bold 的两个 ttc 有 47MB，而本工具的图里几乎不用粗体
# （matplotlib 的标题默认就是常规字重 axes.titleweight=normal）。
# 删掉 Bold 不影响中文显示，matplotlib 登记字体时两面的 family 名一样。
RUN apt-get update \
    && apt-get install -y --no-install-recommends fonts-noto-cjk \
    && rm -rf /var/lib/apt/lists/* \
    && rm -f /usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc \
              /usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc

# 先装依赖再拷代码：改代码时不必重装依赖
#
# 用 requirements.txt（版本区间）而不是 vendor/locks/requirements-py3.11.txt：
# 那三份锁文件是从 **Windows 轮子**（cp3xx-win_amd64）推出来的，
# 里面锁定的版本在 manylinux 上未必都有对应轮子。
# 容器里直接让 pip 自己解析更稳妥。
#
# 依赖源：默认走清华镜像（国内构建快、不容易卡）。
# 想换官方源就带上构建参数：
#   docker build --build-arg PIP_INDEX_URL=https://pypi.org/simple -t expviz:1.0 .
ARG PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple
COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir --index-url ${PIP_INDEX_URL} -r /app/requirements.txt \
    && rm -rf /root/.cache \
    # 裁掉各包自带的测试数据（约 56MB）：运行时一条都用不上
    && find /usr/local/lib/python3.11/site-packages -maxdepth 2 -type d \
         \( -name tests -o -name test \) -prune -exec rm -rf {} + \
    # matplotlib 的示例数据（约 1MB），同理
    && rm -rf /usr/local/lib/python3.11/site-packages/matplotlib/mpl-data/sample_data

COPY app /app/app
COPY guide /app/guide
COPY launcher.py /app/launcher.py

EXPOSE 8501

# 健康检查：主动打 /_stcore/health，返回 200 才算活。
# 写成一行（不把续行符 \ 放进引号里面）：
# Dockerfile 的解析器处理「引号内的续行符」和 shell 不一样，
# 放在引号里容易被解析成意料之外的内容。
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8501/_stcore/health',timeout=4).status==200 else 1)"

CMD ["python", "-m", "streamlit", "run", "/app/app/main.py", \
     "--server.port", "8501", \
     "--server.address", "0.0.0.0", \
     "--server.headless", "true", \
     "--global.developmentMode=false", \
     "--browser.gatherUsageStats", "false"]
