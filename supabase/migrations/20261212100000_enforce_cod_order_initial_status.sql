-- Force every new cash-on-delivery order into the confirmation queue.
-- This preserves guest checkout while preventing a client from inserting a
-- COD order directly into a confirmed/delivered state.
CREATE OR REPLACE FUNCTION private.enforce_cod_order_initial_status()
RETURNS trigger
LANGUAGE plpgsql
SET search_path TO ''
AS $function$
DECLARE
  v_method text := lower(btrim(coalesce(NEW.payment_method, '')));
BEGIN
  IF v_method IN (
    'cash_on_delivery',
    'cash',
    'cod',
    'الدفع عند الاستلام'
  ) THEN
    NEW.status := 'جاري التأكيد';
  END IF;

  RETURN NEW;
END;
$function$;

REVOKE ALL ON FUNCTION private.enforce_cod_order_initial_status()
  FROM PUBLIC, anon, authenticated;

DROP TRIGGER IF EXISTS ab_elory_enforce_cod_initial_status ON public.orders;
CREATE TRIGGER ab_elory_enforce_cod_initial_status
BEFORE INSERT ON public.orders
FOR EACH ROW
EXECUTE FUNCTION private.enforce_cod_order_initial_status();
