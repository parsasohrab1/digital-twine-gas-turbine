# Prepared and generated datasets

`MASTER_DATASET.csv` is the prepared/generated dataset consumed by the current demo pipeline. It is not raw UCI source data and it is not live sensor data from a physical turbine.

- Source/historical UCI files: `../data/raw/`.
- Dataset generation: `../scripts/generate_dataset.py`.
- Dataset merge/preparation: `../scripts/merg_dataset.py`.
- Database import: `../scripts/import_to_db.py`.
- Streaming into Kafka: `../backend/data_pipeline/db_streamer.py`.
