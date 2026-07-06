"""No-op job used at image build time to warm the Ivy package cache.

Starting a SparkSession with the Kafka connector coordinate resolves and
downloads its jars into $HOME/.ivy2; running this once during `docker build`
bakes them into the image so the real job starts fast and offline-capable.
Keep the coordinate in lockstep with spark_job.KAFKA_CONNECTOR.
"""

from pyspark.sql import SparkSession

spark = (
    SparkSession.builder
    .appName("warm")
    .config("spark.jars.packages", "org.apache.spark:spark-sql-kafka-0-10_2.12:3.5.1")
    .getOrCreate()
)
spark.stop()
