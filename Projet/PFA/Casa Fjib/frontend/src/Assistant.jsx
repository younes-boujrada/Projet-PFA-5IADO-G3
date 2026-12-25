import { useEffect, useRef, useState } from 'react';
import { ArrowRight, Compass, List, Map as MapIcon, MapPin, MessageCircle, Search } from 'lucide-react';
import MapView, { hasPin } from './MapView';
import { askAssistant } from './api';
import { answerFor, budget, category, copy, localDate, matchReason } from './resultCopy';
import './assistant.css';

const photos = { casa_04822: 'skyline', casa_04079: 'place_mohammed5', casa_04120: 'ain_diab', casa_00143: 'musee_judaisme' };
const EMPTY = [];
const isPlan = (q) => /\bitiner(?:ary|aries|aire|aires)\b|\bplan\b.*(?:trip|day|journey)|خطط|مسار/i.test(q.normalize('NFD').replace(/[\u0300-\u036f]/g, ''));

function ResultCard({ card, index, ctx, t, lang, selected, pick, focusMap }) {
  const photo = photos[card.id];
  const coords = hasPin(card);
  const date = localDate(card.date, lang);
  return (
    <article id={'match-' + index} className={'match-card' + (selected ? ' selected' : '')} onClick={() => pick(card.id)}>
      <div className="match-top">
        <span className="match-number">{index + 1}</span>
        <div>
          <small>{category(card, t)} · {card.location}</small>
          <h3><button onClick={() => pick(card.id)}>{card.name}</button></h3>
        </div>
        {photo && <img src={'/casa/' + photo + '.webp'} alt="" />}
      </div>
      <p>{matchReason(card, ctx, t, lang)}</p>
      <small className="record-source">{t('source')} · {card.kind === 'event' ? <a href={card.url}>{card.name}</a> : card.id}</small>
      <div className="match-meta">
        <b>{budget(card, t)}</b>
        {card.kind === 'event' ? (
          <span>{date}{card.end_date !== card.date ? ' – ' + localDate(card.end_date, lang) : ''} · {card.time || t('noTime')}</span>
        ) : (
          <>
            {card.subtype && card.subtype !== card.category && <span>{card.subtype.replaceAll('_', ' ')}</span>}
            {card.duration && !['restaurant', 'cafe', 'fast_food'].includes(card.category) && <span>≈ {card.duration} min</span>}
            {(ctx.start || card.category === 'museum') && (
              <span>
                {card.day_hours
                  ? t('hours') + ' · ' + card.day_hours
                  : ctx.start
                    ? t('dayUnknown') + ' ' + localDate(ctx.start, lang)
                    : card.hours_verified
                      ? card.hours
                      : t('noHours')}
              </span>
            )}
          </>
        )}
      </div>
      <div className="match-actions">
        {coords ? (
          <button onClick={(e) => { e.stopPropagation(); focusMap(card.id); }}>
            <MapPin size={15} />{t('view')}
          </button>
        ) : (
          <small>{t('noPin')}</small>
        )}
        {card.url ? (
          <a href={card.url} target="_blank" rel="noreferrer">{t('details')} ↗</a>
        ) : (
          <details>
            <summary>{t('details')}</summary>
            <p>{card.address || card.location}<br />{card.hours_verified ? card.hours : t('noHours')}</p>
          </details>
        )}
      </div>
    </article>
  );
}

export default function Assistant({ active, seed, onOpen, onPlan, language }) {
  const [reply, setReply] = useState(null);
  const [original, setOriginal] = useState('');
  const [current, setCurrent] = useState('');
  const [input, setInput] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  const [selected, setSelected] = useState(null);
  const [tab, setTab] = useState('list');
  const [mobile, setMobile] = useState(() => matchMedia('(max-width:800px)').matches);
  const sequence = useRef(0);
  const handled = useRef(null);
  const submitRef = useRef(null);
  const field = useRef(null);

  const cards = reply?.cards || EMPTY;
  const ctx = reply?.context;
  const lang = language || ctx?.language || 'en';
  const t = copy(lang);

  useEffect(() => {
    const media = matchMedia('(max-width:800px)');
    const sync = () => setMobile(media.matches);
    media.addEventListener('change', sync);
    return () => media.removeEventListener('change', sync);
  }, []);

  async function submit(raw, previous = ctx, base = original) {
    const q = raw.trim();
    if (!q) return;
    if (isPlan(q)) {
      onPlan(q, previous || {});
      return;
    }
    const version = ++sequence.current;
    setBusy(true);
    setError(false);
    setCurrent(q);
    setOriginal(base || q);
    setTab('list');
    setSelected(null);
    setInput('');
    try {
      const next = await askAssistant(q, previous || null, language);
      if (version === sequence.current) {
        setReply(next);
        setOriginal(next.context.topic === q ? q : base || q);
      }
    } catch {
      if (version === sequence.current) {
        setError(true);
        setInput(q);
      }
    } finally {
      if (version === sequence.current) setBusy(false);
    }
  }
  submitRef.current = submit;

  useEffect(() => {
    if (!active || !seed || handled.current === seed) return;
    handled.current = seed;
    sequence.current++;
    setReply(null);
    setCurrent('');
    setOriginal('');
    setInput('');
    setBusy(false);
    setError(false);
    setSelected(null);
    setTab('list');
    if (seed.text) submitRef.current(seed.text, null, '');
    else field.current?.focus();
  }, [active, seed]);

  if (!active) {
    return (
      <button className="guide-launch" onClick={() => onOpen()}>
        <MessageCircle size={19} /> {copy(language || 'en')('ask')}
      </button>
    );
  }

  const visible = !busy && !error;
  function fromPin(id) {
    setSelected(id);
    if (!mobile) {
      const index = cards.findIndex((c) => c.id === id);
      document.getElementById('match-' + index)?.scrollIntoView({ block: 'nearest' });
    }
  }
  const targetCard = cards.find((c) => c.id === selected) || cards.find((c) => hasPin(c)) || null;
  const htmlLang = lang === 'ar' || lang === 'darija' ? 'ar-MA' : lang === 'fr' ? 'fr' : 'en';
  const htmlDir = lang === 'ar' || lang === 'darija' ? 'rtl' : 'ltr';
  const examples = [t('ex1'), t('ex2'), t('ex3')];

  return (
    <div className="discovery-results" lang={htmlLang} dir={htmlDir}>
      <header className="discovery-bar">
        <a href="#home"><Compass size={27} />Casa Fjib.</a>
        <button disabled={busy} onClick={() => onPlan(original || input, ctx || {}, targetCard)}>
          {t('go')} <ArrowRight size={15} />
        </button>
      </header>
      <div className="discovery-layout">
        <main className={'answer-pane ' + (mobile && tab === 'map' ? 'mobile-hide' : '')}>
          <h1 dir="auto">{original || t('title')}</h1>
          {current && current !== original && <div className="refinement" dir="auto">{current}</div>}
          <div className="direct-answer" role="status">
            {busy ? t('loading') : error ? t('unavailable') : reply ? answerFor(reply, t) : null}
          </div>
          <form className="result-search" onSubmit={(e) => { e.preventDefault(); submit(input); }}>
            <Search size={18} />
            <input
              ref={field}
              dir="auto"
              aria-label={t('send')}
              placeholder={t('refine')}
              value={input}
              maxLength={400}
              required
              onChange={(e) => setInput(e.target.value)}
            />
            <button disabled={busy || !input.trim()}>{t('send')}</button>
          </form>
          {visible && !reply && (
            <div className="query-examples">
              {examples.map((q) => <button key={q} onClick={() => submit(q)}>{q}</button>)}
            </div>
          )}
          {visible && reply?.broaden && (
            <button className="broaden" onClick={() => submit(reply.broaden)}>
              {t(({ 'any date': 'anyDate', 'any neighborhood': 'anyArea', 'any budget': 'anyBudget' })[reply.broaden] || reply.broaden)}
            </button>
          )}
          {visible && cards.length > 0 && (
            <div className="result-stack">
              {cards.map((card, i) => (
                <ResultCard
                  key={card.id}
                  {...{ card, index: i, ctx, t, lang, selected: card.id === selected, pick: setSelected }}
                  focusMap={(id) => { setSelected(id); setTab('map'); }}
                />
              ))}
            </div>
          )}
        </main>
        {(!mobile || tab === 'map') && (
          <aside className="discovery-map" aria-label={t('map')}>
            <MapView language={lang} results={visible ? cards : EMPTY} activeId={selected} onResultPick={fromPin} />
            {visible && cards.length > 0 && !cards.some(hasPin) && <div className="map-note">{t('noPin')}</div>}
          </aside>
        )}
      </div>
      {mobile && (
        <button className="view-toggle" onClick={() => setTab(tab === 'list' ? 'map' : 'list')}>
          {tab === 'list' ? <MapIcon size={17} /> : <List size={17} />} {t(tab === 'list' ? 'map' : 'list')} {tab === 'map' && cards.length || ''}
        </button>
      )}
    </div>
  );
}
