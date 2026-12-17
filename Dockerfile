# Imagem do painel de tuberculose de PE. Segue o padrão dos irmãos da família Cenários+ — mesma
# base, mesmo healthcheck, mesmo jeito de subir —, com uma diferença: os dados
# entram por volume e não por `COPY`. São 209 MB que mudam por extração nova,
# não por commit; dentro da imagem, trocar o dado exigiria rebuild.
FROM python:3.13-slim

WORKDIR /app

# Dependências de sistema:
#   curl     → healthcheck
#   libgomp1 → DuckDB usa OpenMP para paralelizar
# geopandas não precisa de GDAL do sistema: pyogrio, shapely e pyproj trazem
# GDAL, GEOS e PROJ nas próprias wheels.
RUN apt-get update && apt-get install -y --no-install-recommends \
        curl \
        libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# Do lock, não do requirements.txt: aquele declara faixas (`streamlit>=1.40`) e
# dois builds do mesmo commit poderiam subir versões diferentes. O lock tem as
# versões exatas com que a suíte passa.
COPY requirements.lock.txt .
# O lock aponta para o wheel do cenarios-core em `vendor/`: vem antes do
# `pip install`, e o build não precisa de rede (nem do GitHub) para o core.
COPY vendor/ vendor/
RUN pip install --no-cache-dir -r requirements.lock.txt

# JS de componente com prazo de cache: sem isto cada gráfico baixava o ECharts
COPY scripts/cache_componentes.py /tmp/
RUN python /tmp/cache_componentes.py && rm /tmp/cache_componentes.py
# abre claro mesmo com o sistema escuro; o botão sol/lua troca
COPY scripts/tema_padrao_claro.py /tmp/
RUN python /tmp/tema_padrao_claro.py && rm /tmp/tema_padrao_claro.py

COPY app.py .
COPY src/ src/
COPY assets/ assets/
COPY .streamlit/ .streamlit/

EXPOSE 8501

# O caminho do healthcheck inclui o subcaminho: sob `baseUrlPath`, o Streamlit
# serve `/cenarios/tbpe/_stcore/health` e a raiz responde 404. O painel irmão
# de Recife ficou meses com healthcheck vermelho por causa disso.
HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
    CMD curl --fail http://localhost:8501/cenarios/tbpe/_stcore/health || exit 1

ENTRYPOINT ["streamlit", "run", "app.py", \
    "--server.port=8501", \
    "--server.address=0.0.0.0", \
    "--server.baseUrlPath=cenarios/tbpe", \
    "--server.headless=true", \
    "--server.enableCORS=false", \
    "--server.enableXsrfProtection=true", \
    "--browser.gatherUsageStats=false"]
