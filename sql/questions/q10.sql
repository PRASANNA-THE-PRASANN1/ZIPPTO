-- One order_id per real order: covers exact copies and app/legacy_pos double logging.
SELECT count(*) - count(DISTINCT order_id) AS duplicate_rows_removed FROM raw_orders;
