-- Keep the overall price prediction budget above the 3-second rental-api HTTP timeout.
-- Preserve an explicitly customized value; update installations still using the old default.
UPDATE system_configs
SET config_value = CASE
        WHEN config_value = '2000' THEN '5000'
        ELSE config_value
    END,
    default_value = '5000'
WHERE config_key = 'ai.price.timeout_ms';
