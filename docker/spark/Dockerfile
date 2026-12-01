FROM apache/spark:3.5.10-scala2.12-java17-python3-r-ubuntu

USER root

COPY requirements-spark.txt /tmp/requirements-spark.txt
RUN pip3 install --no-cache-dir -r /tmp/requirements-spark.txt \
    && mkdir -p /opt/project/distributed /opt/project/streaming \
        /opt/spark/checkpoints /opt/spark/dlq /home/spark/.ivy2 /lake \
    && chown -R 185:0 /opt/project /opt/spark/checkpoints /opt/spark/dlq \
        /home/spark/.ivy2 /lake

COPY distributed/ /opt/project/distributed/
COPY streaming/ /opt/project/streaming/

WORKDIR /opt/project
USER 185
