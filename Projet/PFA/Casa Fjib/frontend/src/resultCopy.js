// Order: English, French, Arabic, Moroccan Darija.
const phrases = {
  ask: ['Ask Casa Fjib', 'Demander à Casa Fjib', 'اسأل Casa Fjib', 'سول Casa Fjib'],
  title: ['What would you like to discover?', 'Que souhaitez-vous découvrir ?', 'ماذا ترغب في اكتشافه؟', 'شنو بغيتي تكتاشف؟'],
  send: ['Search', 'Rechercher', 'ابحث', 'قلّب'],
  refine: ['Refine your search…', 'Précisez votre recherche…', 'عدّل بحثك…', 'دقّق البحث ديالك…'],
  go: ['Create an itinerary', 'Créer un itinéraire', 'إنشاء مسار', 'وجّد مسار'],
  list: ['Results', 'Résultats', 'النتائج', 'النتائج'],
  map: ['Map', 'Carte', 'الخريطة', 'الخريطة'],
  view: ['View on map', 'Voir sur la carte', 'عرض على الخريطة', 'شوف فالخريطة'],
  details: ['View details', 'Voir les détails', 'عرض التفاصيل', 'شوف التفاصيل'],
  noPin: ['Map location unavailable', 'Localisation cartographique indisponible', 'الموقع على الخريطة غير متاح', 'الموقع فالخريطة ما متوفرش'],
  estimate: ['Estimate per visitor', 'Estimation par visiteur', 'تقدير للشخص', 'تقدير للشخص'],
  ticket: ['Per ticket', 'Par billet', 'للتذكرة', 'للتذكرة'],
  unknown: ['Price unavailable', 'Prix indisponible', 'السعر غير متاح', 'الثمن ما متوفرش'],
  hours: ['Verified hours', 'Horaires vérifiés', 'ساعات العمل مؤكدة', 'الوقت المؤكد'],
  noHours: ['Hours unverified', 'Horaires non vérifiés', 'ساعات العمل غير مؤكدة', 'الوقت ما تأكدش'],
  noTime: ['Time unavailable', 'Heure indisponible', 'الوقت غير متاح', 'الساعة ما متوفرةش'],
  quiet: ['Quiet seating is unverified.', 'Le calme sur place reste à vérifier.', 'الهدوء في مكان الجلوس غير مؤكد.', 'الهدوء فالجلوس ما تأكدش.'],
  group: ['Group seating is unverified.', 'Les places pour un groupe restent à vérifier.', 'توافر مقاعد للمجموعات غير مؤكد.', 'بلايص المجموعة ما تأكدوش.'],
  none: ['No confirmed matches', 'Aucun résultat confirmé', 'لا توجد نتائج مؤكدة', 'ما لقيناش نتيجة مؤكدة'],
  loading: ['Looking through the Casablanca catalog…', 'Recherche dans le catalogue de Casablanca…', 'جارٍ البحث في دليل الدار البيضاء…', 'كنقلبو فدليل كازا…'],
  pick: ['Our first suggestion', 'Notre première suggestion', 'اقتراحنا الأول', 'أول اقتراح'],
  anyDate: ['Try any date', 'Élargir à toutes les dates', 'البحث في كل التواريخ', 'قلّب فجميع التواريخ'],
  anyBudget: ['Remove budget limit', 'Retirer le plafond de prix', 'إزالة حد السعر', 'حيّد حد الثمن'],
  anyArea: ['Search all neighborhoods', 'Explorer tous les quartiers', 'البحث في كل الأحياء', 'قلّب فجميع الأحياء'],
  cheap: ['Something cheaper', 'Moins cher', 'أرخص', 'شي حاجة رخيصة'],
  clarify: ['Which category or neighborhood interests you?', 'Quelle catégorie ou quel quartier vous intéresse ?', 'أي فئة أو حي يهمك؟', 'شنو النوع ولا الحي اللي بغيتي؟'],
  max: ['What is your maximum budget in MAD?', 'Quel est votre budget maximum en MAD ?', 'ما هي ميزانيتك القصوى بالدرهم؟', 'شحال الميزانية القصوى بالدرهم؟'],
  food: ['Restaurant', 'Restaurant', 'مطعم', 'مطعم'],
  cafe: ['Café', 'Café', 'مقهى', 'قهوة'],
  museum: ['Museum', 'Musée', 'متحف', 'متحف'],
  park: ['Park', 'Parc', 'حديقة', 'حديقة'],
  beach: ['Beach', 'Plage', 'شاطئ', 'شاطئ'],
  concert: ['Concert', 'Concert', 'حفل موسيقي', 'حفلة'],
  entertainment: ['Activity', 'Activité', 'نشاط', 'نشاط'],
  attraction: ['Attraction', 'Site à visiter', 'معلم سياحي', 'بلاصة للزيارة'],
  shopping: ['Shopping', 'Shopping', 'تسوق', 'تسوق'],
  accommodation: ['Accommodation', 'Hébergement', 'إقامة', 'بلاصة للنعاس'],
  fast_food: ['Fast food', 'Fast-food', 'وجبات سريعة', 'ماكلة سريعة'],
  bar: ['Bar', 'Bar', 'حانة', 'بار'],
  nightclub: ['Nightclub', 'Discothèque', 'ملهى ليلي', 'ملهى ليلي'],
  dayUnknown: ['Opening unconfirmed for', 'Ouverture non confirmée le', 'الفتح غير مؤكد يوم', 'ما تأكدش واش محلول نهار'],
  located: ['Catalog match', 'Lieu répertorié', 'مكان مدرج في الدليل', 'بلاصة مسجلة فالدليل'],
  below: ['Starting below', 'Prix de départ inférieur à', 'السعر أقل من', 'الثمن أقل من'],
  unavailable: ['Search unavailable. Please retry.', 'Recherche indisponible. Réessayez.', 'البحث غير متاح. حاول مرة أخرى.', 'البحث ما متوفرش. عاود جرّب.'],
  source: ['Source', 'Source', 'المصدر', 'المصدر'],
  currency: ['MAD', 'MAD', 'درهم', 'درهم'],
  ex1: ['Best places to eat with friends', 'Les meilleurs endroits pour manger entre amis', 'أفضل أماكن الأكل مع الأصدقاء', 'أحسن بلايص للماكلة مع صحابك'],
  ex2: ['A quiet café in Maarif', 'Un café calme à Maârif', 'مقهى هادئ في المعاريف', 'قهوة هادية فالمعاريف'],
  ex3: ['Concerts in Casablanca this weekend', 'Concerts à Casablanca ce week-end', 'حفلات في الدار البيضاء هذا الأسبوع', 'حفلات فكازا هاد الويكاند'],
};

export function copy(lang = 'en') {
  const pos = Math.max(0, ['en', 'fr', 'ar', 'darija'].indexOf(lang));
  return (key) => phrases[key]?.[pos] || key;
}

export function category(card, t) {
  const key = card.category === 'restaurant' ? 'food' : card.category;
  const label = t(key);
  return label === key ? String(card.category || '').replaceAll('_', ' ') : label;
}

export function budget(card, t) {
  if (card.low == null) return t('unknown');
  const range = card.high != null && card.high !== card.low ? '–' + card.high : '';
  const extra = card.estimated ? t('estimate') : card.kind === 'event' ? t('ticket') : '';
  return `${card.low}${range} ${t('currency')}${extra ? ' · ' + extra : ''}`;
}

export function localDate(value, lang) {
  if (!value) return '';
  const locale = { en: 'en-GB', fr: 'fr-FR', ar: 'ar-MA', darija: 'ar-MA' }[lang] || 'en-GB';
  return new Intl.DateTimeFormat(locale, {
    weekday: 'short',
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    timeZone: 'UTC',
  }).format(new Date(value + 'T12:00:00Z'));
}

export function matchReason(card, ctx, t, lang = 'en') {
  if (lang === 'en') return card.reason;
  const facts = [category(card, t), card.location];
  if (card.day_hours) facts.push(t('hours') + ' ' + card.day_hours);
  else if (card.date) facts.push(localDate(card.date, lang));
  if (ctx?.budget != null && card.low != null) facts.push(budget(card, t));
  return t('located') + ' · ' + facts.filter(Boolean).join(' · ') + '.';
}

export function answerFor(reply, t) {
  // The backend now answers in the requested language; keep a safe fallback.
  return reply?.answer || t('unavailable');
}
