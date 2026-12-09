
INSERT INTO stores (store_id, store_name, timezone)
VALUES
    (1, 'Vellore Central', 'Asia/Kolkata'),
    (2, 'Chennai Central', 'Asia/Kolkata'),
    (3, 'Hyderabad Central', 'Asia/Kolkata')
ON CONFLICT (store_id) DO NOTHING;
