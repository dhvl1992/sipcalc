-- Momentum: link the bot login to you
-- Run AFTER you created the bot user (Supabase → Authentication → Users → Add user, "Auto Confirm User" ON).
-- Replace the two emails below, then SQL Editor → New query → Run. Safe to run again.

insert into momentum_bot (bot_id, owner_id)
select b.id, o.id
from auth.users b, auth.users o
where b.email = 'BOT_EMAIL_HERE'        -- the bot login you just created
  and o.email = 'YOUR_EMAIL_HERE'       -- the email you use to log in to MyBrain
on conflict (bot_id) do update set owner_id = excluded.owner_id;

-- Check: must show exactly 1 row. 0 rows = an email above is wrong.
select b.email as bot, o.email as owner
from momentum_bot m join auth.users b on b.id = m.bot_id join auth.users o on o.id = m.owner_id;
