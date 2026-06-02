import { createClient } from "@supabase/supabase-js";

// Browser client using the publishable key (RLS-bound). Never the secret key.
export const supabase = createClient(
  process.env.NEXT_PUBLIC_SUPABASE_URL!,
  process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY!,
);
