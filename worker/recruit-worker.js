// Cloudflare Worker: прокси заявок на вступление в Discord webhook.
// Секреты кладутся НЕ в код, а в Variables: DISCORD_WEBHOOK_URL (Settings → Variables and Secrets).
// Ограничения: не более ~5 заявок с одного IP в 10 минут (бот-фильтр простыми средствами).

export default {
  async fetch(request, env) {
    if (request.method === 'OPTIONS') {
      return cors(new Response(null, { status: 204 }));
    }
    if (request.method !== 'POST') {
      return cors(new Response('method not allowed', { status: 405 }));
    }

    let body;
    try {
      body = await request.json();
    } catch {
      return cors(json({ ok: false, error: 'bad json' }, 400));
    }

    const pilot = str(body.pilot);
    const corp = str(body.corp);
    const sp = str(body.sp);
    const activity = str(body.activity);
    const contact = str(body.contact);
    const comment = str(body.comment);

    // валидация полей формы
    if (!pilot || !contact) {
      return cors(json({ ok: false, error: 'укажите имя пилота и контакт' }, 400));
    }
    if ([pilot, corp, sp, activity, contact, comment].some(v => v.length > 500)) {
      return cors(json({ ok: false, error: 'слишком длинное поле' }, 400));
    }

    // примитивный rate limit: KV нет — держим счётчик в памяти изолята.
    // бесплатно и без настроек; после рестарта изолята счётчик обнуляется, это ок.
    const ip = request.headers.get('cf-connecting-ip') || 'unknown';
    const now = Date.now();
    const hits = (hitsByIp.get(ip) || []).filter(t => now - t < 10 * 60 * 1000);
    if (hits.length >= 5) {
      return cors(json({ ok: false, error: 'слишком много заявок, попробуйте позже' }, 429));
    }
    hits.push(now);
    hitsByIp.set(ip, hits);

    // honeypot: скрытое поле, заполненное ботом
    if (str(body.website)) {
      return cors(json({ ok: true })); // молча съедаем
    }

    const webhook = env.DISCORD_WEBHOOK_URL;
    if (!webhook) {
      return cors(json({ ok: false, error: 'webhook not configured' }, 500));
    }

    const payload = {
      username: 'DarkSide Recruitment',
      embeds: [{
        title: 'Новая заявка на вступление',
        color: 0xe11d2e,
        fields: [
          { name: 'Пилот', value: pilot, inline: true },
          { name: 'Корпорация', value: corp || '—', inline: true },
          { name: 'Skillpoints', value: sp || '—', inline: true },
          { name: 'Активность', value: activity || '—', inline: true },
          { name: 'Контакт', value: contact, inline: true },
          { name: 'Комментарий', value: comment || '—' },
        ],
        timestamp: new Date().toISOString(),
      }],
    };

    const resp = await fetch(webhook, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });

    if (!resp.ok) {
      return cors(json({ ok: false, error: 'discord error ' + resp.status }, 502));
    }
    return cors(json({ ok: true }));
  },
};

const hitsByIp = new Map();

const str = v => (typeof v === 'string' ? v.trim() : '');

const cors = resp => {
  resp.headers.set('Access-Control-Allow-Origin', '*');
  resp.headers.set('Access-Control-Allow-Methods', 'POST, OPTIONS');
  resp.headers.set('Access-Control-Allow-Headers', 'Content-Type');
  return resp;
};

const json = (obj, status = 200) => new Response(JSON.stringify(obj), {
  status,
  headers: { 'Content-Type': 'application/json' },
});
