from django.db import migrations


BALANCE_SQL = """
CREATE FUNCTION oyna_check_split_balance() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    split_id uuid;
    booking_total bigint;
    allocated numeric;
    shares bigint;
BEGIN
    IF TG_TABLE_NAME = 'splits_splitgroup' THEN
        split_id := NEW.id;
    ELSIF TG_OP = 'DELETE' THEN
        split_id := OLD.group_id;
    ELSE
        split_id := NEW.group_id;
    END IF;

    SELECT b.total_price_kzt INTO booking_total
      FROM splits_splitgroup g JOIN bookings_booking b ON b.id = g.booking_id
      WHERE g.id = split_id AND b.player_id IS NOT NULL;

    SELECT count(*), sum(amount_kzt) INTO shares, allocated
      FROM splits_splitshare WHERE group_id = split_id;

    IF booking_total IS NULL OR shares NOT BETWEEN 2 AND 30 OR allocated IS DISTINCT FROM booking_total THEN
        RAISE EXCEPTION 'Split shares must add up to the private booking total'
            USING ERRCODE = '23514', CONSTRAINT = 'split_allocation_balanced';
    END IF;
    RETURN NULL;
END;
$$;

CREATE FUNCTION oyna_keep_split_terms() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_TABLE_NAME = 'splits_splitshare' THEN
        IF ROW(OLD.group_id, OLD.player_id, OLD.ordinal, OLD.amount_kzt)
            IS DISTINCT FROM ROW(NEW.group_id, NEW.player_id, NEW.ordinal, NEW.amount_kzt) THEN
            RAISE EXCEPTION 'Sent split shares are immutable'
                USING ERRCODE = '23514', CONSTRAINT = 'split_share_terms_immutable';
        END IF;
    ELSIF ROW(OLD.booking_id, OLD.mode) IS DISTINCT FROM ROW(NEW.booking_id, NEW.mode) THEN
        RAISE EXCEPTION 'Sent split group terms are immutable'
            USING ERRCODE = '23514', CONSTRAINT = 'split_group_terms_immutable';
    END IF;
    RETURN NEW;
END;
$$;

CREATE CONSTRAINT TRIGGER split_group_balance AFTER INSERT ON splits_splitgroup
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION oyna_check_split_balance();
CREATE CONSTRAINT TRIGGER split_share_balance AFTER INSERT OR DELETE ON splits_splitshare
    DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION oyna_check_split_balance();
CREATE TRIGGER split_share_terms BEFORE UPDATE ON splits_splitshare
    FOR EACH ROW EXECUTE FUNCTION oyna_keep_split_terms();
CREATE TRIGGER split_group_terms BEFORE UPDATE ON splits_splitgroup
    FOR EACH ROW EXECUTE FUNCTION oyna_keep_split_terms();
"""

REVERSE_SQL = """
DROP TRIGGER split_group_terms ON splits_splitgroup;
DROP TRIGGER split_share_terms ON splits_splitshare;
DROP TRIGGER split_share_balance ON splits_splitshare;
DROP TRIGGER split_group_balance ON splits_splitgroup;
DROP FUNCTION oyna_keep_split_terms();
DROP FUNCTION oyna_check_split_balance();
"""


class Migration(migrations.Migration):
    dependencies = [("splits", "0001_initial")]
    operations = [migrations.RunSQL(BALANCE_SQL, REVERSE_SQL)]
