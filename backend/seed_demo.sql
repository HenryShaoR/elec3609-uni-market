-- Local development only: deletes ALL application data and resets identities.
-- Apply migrations first. Django migration/content-type/permission metadata is retained.
-- Re-running this file resets the same demo dataset in one transaction.
-- All five accounts use the password abcd1234 (Django PBKDF2-SHA256 hash).
-- Run from the repository root as the root superuser:
-- docker compose exec -T db sh -c 'psql -U "${POSTGRES_USER:-root}" -d "${POSTGRES_DB:-unimarket}" -v ON_ERROR_STOP=1' < backend/seed_demo.sql

BEGIN;
SET LOCAL lock_timeout = '10s';

TRUNCATE TABLE
    accounts_notification, accounts_rating, accounts_user_groups,
    accounts_user_user_permissions, auth_group_permissions, auth_group,
    catalog_product_tags, catalog_productimage, catalog_savedproduct,
    chat_offer, chat_message, chat_conversation, django_admin_log, django_session,
    moderation_peerreviewvote, moderation_report, payments_transaction,
    orders_order, totp_device, catalog_product, catalog_category, catalog_tag,
    accounts_user
RESTART IDENTITY;

INSERT INTO accounts_user
    (username, email, display_name, first_name, last_name, password,
     is_superuser, is_staff, is_active, date_joined, balance, stripe_account_id)
SELECT username, username || '@uni.edu', display_name, first_name, '',
       'pbkdf2_sha256$1000000$UniMarketDemoSeed2026$E8asexKNZo/uuv5+yQK2/uZQ5yOytv5h559B79PjLOk=',
       username = 'admin', username = 'admin', TRUE, CURRENT_TIMESTAMP, 0, ''
FROM (VALUES
    ('admin', 'UniMarket Admin', 'Admin'),
    ('alice', 'Alice', 'Alice'),
    ('bob', 'Bob', 'Bob'),
    ('charlie', 'Charlie', 'Charlie'),
    ('diana', 'Diana', 'Diana')
) AS users(username, display_name, first_name);

INSERT INTO catalog_category (name, slug, position) VALUES
    ('Textbooks', 'textbooks', 1),
    ('Electronics', 'electronics', 2),
    ('Furniture', 'furniture', 3),
    ('Clothing', 'clothing', 4),
    ('Appliances', 'appliances', 5),
    ('Sports', 'sports', 6),
    ('Other', 'other', 7);

INSERT INTO catalog_tag (name, slug)
SELECT slug, slug FROM (VALUES
    ('engineering'), ('science'), ('business'), ('design'),
    ('first-year'), ('postgraduate'), ('free-delivery'), ('urgent')
) AS tags(slug);

-- Product descriptions, prices, conditions and tags reuse seed_demo.py.
-- Other listings start available, without orphaned sold/reserved states.
CREATE TEMP TABLE demo_listings (
    position integer, title text, description text, price numeric(9, 2),
    condition text, category_slug text, tag_slugs text[], seller_username text
) ON COMMIT DROP;

INSERT INTO demo_listings VALUES
    (1, 'Organic Chemistry 9th ed', 'Barely used, no highlighting. Comes with the solutions booklet.', 45, 'like_new', 'textbooks', ARRAY['science', 'first-year']::text[], 'alice'),
    (2, 'Engineering Mathematics 5th', 'Clean copy, spine intact. Covers MATH1001 and MATH1002.', 55, 'like_new', 'textbooks', ARRAY['engineering', 'first-year']::text[], 'bob'),
    (3, 'Intro to Microeconomics', 'Some pencil notes in the margins, all erasable.', 30, 'good', 'textbooks', ARRAY['business']::text[], 'charlie'),
    (4, 'Data Structures in Java', 'Third edition, small tear on the back cover.', 25, 'fair', 'textbooks', ARRAY['engineering']::text[], 'diana'),
    (5, 'Anatomy colouring atlas', 'Half completed, rest is blank. Great for revision.', 18, 'good', 'textbooks', ARRAY['science']::text[], 'alice'),
    (6, 'Mechanical keyboard', 'Brown switches, includes braided cable and keycap puller.', 70, 'like_new', 'electronics', ARRAY['design']::text[], 'alice'),
    (7, 'Dell 24in monitor', '1080p, one HDMI and one DisplayPort. Stand included.', 95, 'good', 'electronics', ARRAY[]::text[], 'charlie'),
    (8, 'Wacom drawing tablet', 'Small size, pen and two spare nibs.', 60, 'good', 'electronics', ARRAY['design']::text[], 'diana'),
    (9, 'Noise cancelling headphones', 'Battery still lasts a full day. Case has scuffs.', 110, 'fair', 'electronics', ARRAY[]::text[], 'alice'),
    (10, 'USB-C hub, 7 ports', 'Never used, still in the box.', 22, 'new', 'electronics', ARRAY['urgent']::text[], 'bob'),
    (11, 'Scientific calculator', 'Approved for exams. Cover included.', 20, 'good', 'electronics', ARRAY['first-year']::text[], 'charlie'),
    (12, 'Ikea desk lamp', 'Works fine, small scratch on the base.', 12, 'good', 'furniture', ARRAY['free-delivery']::text[], 'diana'),
    (13, 'Study desk 120cm', 'Solid pine. Collection only, fits in a hatchback.', 65, 'good', 'furniture', ARRAY[]::text[], 'alice'),
    (14, 'Office chair with lumbar support', 'Height adjustable, one castor squeaks.', 48, 'fair', 'furniture', ARRAY[]::text[], 'bob'),
    (15, 'Bookshelf, 4 tiers', 'Flat packed again, all screws in a bag.', 35, 'good', 'furniture', ARRAY['free-delivery']::text[], 'charlie'),
    (16, 'Bedside table', 'One drawer, matches most Ikea sets.', 25, 'good', 'furniture', ARRAY[]::text[], 'diana'),
    (17, 'Kettle 1.7L', 'Boils fast, moving out sale.', 15, 'good', 'appliances', ARRAY[]::text[], 'alice'),
    (18, 'Microwave 20L', 'Clean inside, turntable included.', 55, 'good', 'appliances', ARRAY['urgent']::text[], 'bob'),
    (19, 'Rice cooker', 'Used one semester. Measuring cup included.', 28, 'like_new', 'appliances', ARRAY[]::text[], 'charlie'),
    (20, 'Mini fridge 50L', 'Quiet, fits under a desk. Needs defrosting once a term.', 80, 'fair', 'appliances', ARRAY[]::text[], 'diana'),
    (21, 'Road bike 54cm', 'Needs new brake pads, otherwise rides well.', 180, 'fair', 'sports', ARRAY['urgent']::text[], 'alice'),
    (22, 'Yoga mat and blocks', 'Wiped down, no tears.', 20, 'good', 'sports', ARRAY[]::text[], 'bob'),
    (23, 'Tennis racquet', 'Restrung last month, grip replaced.', 40, 'good', 'sports', ARRAY[]::text[], 'charlie'),
    (24, 'Winter jacket size M', 'Warm, barely worn. Hood detaches.', 40, 'good', 'clothing', ARRAY[]::text[], 'diana'),
    (25, 'Graduation gown, medium', 'Used once. Dry cleaned since.', 30, 'like_new', 'clothing', ARRAY[]::text[], 'alice'),
    (26, 'Lab coat size S', 'Required for CHEM1001. No stains.', 15, 'good', 'clothing', ARRAY['science']::text[], 'bob'),
    (27, 'Desk plant with pot', 'Low maintenance pothos, hard to kill.', 10, 'good', 'other', ARRAY[]::text[], 'charlie'),
    (28, 'Whiteboard 60x90cm', 'Comes with four markers and an eraser.', 24, 'good', 'other', ARRAY['free-delivery']::text[], 'diana');

INSERT INTO catalog_product
    (title, description, price, condition, status, allows_pickup, allows_delivery,
     delivery_fee, is_deleted, removed_by, created_at, updated_at, category_id, seller_id)
SELECT listing.title, listing.description, listing.price, listing.condition,
       CASE WHEN listing.title = 'Mechanical keyboard' THEN 'sold' ELSE 'available' END,
       TRUE, 'free-delivery' = ANY(listing.tag_slugs),
       CASE WHEN 'free-delivery' = ANY(listing.tag_slugs) THEN 0 ELSE NULL END,
       FALSE, '', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP, category.id, seller.id
FROM demo_listings listing
JOIN catalog_category category ON category.slug = listing.category_slug
JOIN accounts_user seller ON seller.username = listing.seller_username
ORDER BY listing.position;

INSERT INTO catalog_product_tags (product_id, tag_id)
SELECT product.id, tag.id
FROM demo_listings listing
JOIN catalog_product product ON product.title = listing.title
JOIN catalog_tag tag ON tag.slug = ANY(listing.tag_slugs);

-- A paid purchase by Bob from Alice, reported an hour after payment.
-- Match Report.save()/Order.sync_completion_timer(): unresolved order tickets
-- put paid orders under_review, pause completion and retain the remaining time.
INSERT INTO orders_order
    (number, product_id, buyer_id, seller_id, status, price, delivery_fee,
     shipping_address, created_at, expires_at, closed_at, paid_at,
     completion_due_at, completion_paused_at, completion_remaining)
SELECT 'UM-23456789', product.id, buyer.id, product.seller_id, 'under_review',
       product.price, NULL, NULL,
       CURRENT_TIMESTAMP - INTERVAL '70 minutes',
       CURRENT_TIMESTAMP - INTERVAL '40 minutes',
       CURRENT_TIMESTAMP - INTERVAL '1 hour',
       CURRENT_TIMESTAMP - INTERVAL '1 hour',
       NULL, CURRENT_TIMESTAMP, INTERVAL '167 hours'
FROM catalog_product product
JOIN accounts_user buyer ON buyer.username = 'bob'
WHERE product.title = 'Mechanical keyboard';

-- Completed purchase: Alice buys Bob's mathematics textbook for A$55.
INSERT INTO orders_order
    (number, product_id, buyer_id, seller_id, status, price, delivery_fee,
     shipping_address, created_at, expires_at, closed_at, paid_at,
     completion_due_at, completion_paused_at, completion_remaining)
SELECT 'UM-3456789A', product.id, buyer.id, product.seller_id, 'completed',
       product.price, NULL, NULL,
       CURRENT_TIMESTAMP - INTERVAL '2 days 10 minutes',
       CURRENT_TIMESTAMP - INTERVAL '1 day 23 hours 40 minutes',
       CURRENT_TIMESTAMP - INTERVAL '1 day',
       CURRENT_TIMESTAMP - INTERVAL '2 days', NULL, NULL, NULL
FROM catalog_product product
JOIN accounts_user buyer ON buyer.username = 'alice'
JOIN accounts_user seller ON seller.id = product.seller_id AND seller.username = 'bob'
WHERE product.title = 'Engineering Mathematics 5th';

UPDATE catalog_product SET status = 'sold', updated_at = CURRENT_TIMESTAMP
WHERE id = (SELECT product_id FROM orders_order WHERE number = 'UM-3456789A');

-- Mirror Order.complete(): credit the seller once and record the earning.
WITH earning AS (
    INSERT INTO payments_transaction (user_id, order_id, amount, type, description, created_at)
    SELECT purchase.seller_id, purchase.id, purchase.price, 'earning',
           'Sale of ' || product.title, purchase.closed_at
    FROM orders_order purchase
    JOIN catalog_product product ON product.id = purchase.product_id
    WHERE purchase.number = 'UM-3456789A'
    RETURNING user_id, amount
)
UPDATE accounts_user seller SET balance = seller.balance + earning.amount
FROM earning WHERE seller.id = earning.user_id;

INSERT INTO accounts_notification (user_id, kind, title, body, product_id, created_at)
SELECT seller_id, 'order_placed', 'Order completed',
       'Order ' || number || ' has been completed. ' || price || ' has been added to your balance.',
       product_id, closed_at
FROM orders_order WHERE number = 'UM-3456789A';

-- Report 1: Alice's listing, reported by Bob. Remains open at a 1:1 tie;
-- the current app requires at least three votes before community resolution.
INSERT INTO moderation_report
    (reporter_id, product_id, order_id, reason, detail, status,
     resolution_note, created_at, resolved_at)
SELECT reporter.id, product.id, NULL, 'misleading',
       'The listing says the solutions booklet is included, but the seller says it is missing.',
       'open', '', CURRENT_TIMESTAMP - INTERVAL '30 minutes', NULL
FROM catalog_product product
JOIN accounts_user reporter ON reporter.username = 'bob'
WHERE product.title = 'Organic Chemistry 9th ed';

INSERT INTO moderation_peerreviewvote (report_id, user_id, decision, created_at)
SELECT report.id, voter.id, votes.decision, CURRENT_TIMESTAMP - INTERVAL '10 minutes'
FROM (VALUES ('charlie', 'uphold'), ('diana', 'dismiss')) AS votes(username, decision)
JOIN accounts_user voter ON voter.username = votes.username
CROSS JOIN moderation_report report
WHERE report.order_id IS NULL;

-- Report 2: paid-order dispute, with no community votes.
INSERT INTO moderation_report
    (reporter_id, product_id, order_id, reason, detail, status,
     resolution_note, created_at, resolved_at)
SELECT buyer_id, product_id, id, 'misleading',
       'I paid for this keyboard, but several keys do not work despite the listing description.',
       'open', '', CURRENT_TIMESTAMP, NULL
FROM orders_order WHERE number = 'UM-23456789';

-- Reuse the existing demo ratings across the four student accounts.
INSERT INTO accounts_rating (subject_id, rater_id, order_id, score, comment, created_at)
SELECT subject.id, rater.id, NULL, rating.score, rating.comment, CURRENT_TIMESTAMP
FROM (VALUES
    ('alice', 'bob', 5, 'Met on campus, exactly as described.'),
    ('alice', 'charlie', 5, 'Quick replies and a fair price.'),
    ('alice', 'diana', 4, 'Good condition, pickup was a bit of a trek.'),
    ('bob', 'alice', 5, 'Textbook arrived spotless.'),
    ('bob', 'charlie', 4, 'Happy with it overall.'),
    ('bob', 'diana', 5, 'Would buy from again.'),
    ('charlie', 'alice', 4, 'Slight delay but kept me updated.'),
    ('charlie', 'bob', 5, 'Very easy handover.'),
    ('diana', 'alice', 3, 'Item fine, took a while to arrange a time.'),
    ('diana', 'charlie', 4, 'No complaints.')
) AS rating(subject_username, rater_username, score, comment)
JOIN accounts_user subject ON subject.username = rating.subject_username
JOIN accounts_user rater ON rater.username = rating.rater_username;

-- Check the requested scenarios before committing any destructive changes.
SET CONSTRAINTS ALL IMMEDIATE;
DO $$
BEGIN
    IF (SELECT COUNT(*) FROM accounts_user) <> 5
       OR (SELECT COUNT(*) FROM accounts_user WHERE is_staff AND is_superuser AND email = 'admin@uni.edu') <> 1
       OR (SELECT COUNT(*) FROM catalog_product) <> 28
       OR (SELECT COUNT(*) FROM orders_order) <> 2
       OR (SELECT COUNT(*) FROM moderation_report) <> 2
       OR (SELECT COUNT(*) FROM moderation_peerreviewvote) <> 2 THEN
        RAISE EXCEPTION 'Unexpected demo seed row counts';
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM moderation_report report
        JOIN catalog_product product ON product.id = report.product_id
        JOIN accounts_user seller ON seller.id = product.seller_id
        JOIN accounts_user reporter ON reporter.id = report.reporter_id
        WHERE seller.email = 'alice@uni.edu' AND reporter.email = 'bob@uni.edu'
          AND report.order_id IS NULL AND report.status = 'open'
          AND (SELECT COUNT(*) FROM moderation_peerreviewvote WHERE report_id = report.id AND decision = 'uphold') = 1
          AND (SELECT COUNT(*) FROM moderation_peerreviewvote WHERE report_id = report.id AND decision = 'dismiss') = 1
    ) THEN
        RAISE EXCEPTION 'Missing tied listing report';
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM moderation_report report
        JOIN orders_order purchase ON purchase.id = report.order_id
        WHERE purchase.status = 'under_review' AND purchase.paid_at IS NOT NULL
          AND purchase.product_id = report.product_id AND purchase.buyer_id = report.reporter_id
          AND purchase.completion_paused_at IS NOT NULL AND purchase.completion_due_at IS NULL
          AND purchase.completion_remaining = INTERVAL '167 hours'
          AND NOT EXISTS (SELECT 1 FROM moderation_peerreviewvote WHERE report_id = report.id)
    ) THEN
        RAISE EXCEPTION 'Missing unvoted paid-order report or paused completion timer';
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM orders_order purchase
        JOIN accounts_user buyer ON buyer.id = purchase.buyer_id
        JOIN accounts_user seller ON seller.id = purchase.seller_id
        JOIN catalog_product product ON product.id = purchase.product_id
        JOIN payments_transaction earning ON earning.order_id = purchase.id
        WHERE purchase.number = 'UM-3456789A' AND purchase.status = 'completed'
          AND buyer.email = 'alice@uni.edu' AND seller.email = 'bob@uni.edu'
          AND product.status = 'sold' AND purchase.paid_at IS NOT NULL
          AND purchase.closed_at > purchase.paid_at
          AND purchase.completion_due_at IS NULL AND purchase.completion_paused_at IS NULL
          AND purchase.completion_remaining IS NULL
          AND earning.type = 'earning' AND earning.user_id = seller.id
          AND earning.amount = 55 AND seller.balance = 55
    ) THEN
        RAISE EXCEPTION 'Missing completed purchase for Alice or seller settlement';
    END IF;
END $$;

COMMIT;
