// Order: English, French, Arabic, Moroccan Darija.
const phrases = {
  ask:['Ask Casa Fjib','Demander à Casa Fjib','اسأل كازا فجيب','سول كازا فجيب'],
  explore:['Explore Casablanca','Explorer Casablanca','اكتشف الدار البيضاء','اكتاشف كازا'],
  title:['What would you like to discover?','Que souhaitez-vous découvrir ?','ما الذي ترغب في اكتشافه؟','شنو بغيتي تكتاشف؟'],
  send:['Search','Rechercher','بحث','قلّب'],
  refine:['Refine your search…','Précisez votre recherche…','عدّل بحثك…','دقّق البحث ديالك…'],
  go:['Create an itinerary','Créer un itinéraire','إنشاء مسار','وجد مسار'],
  list:['Results','Résultats','النتائج','النتائج'],
  map:['Map','Carte','الخريطة','الخريطة'],
  view:['View on map','Voir sur la carte','عرض على الخريطة','شوف فالخريطة'],
  details:['View details','Voir les détails','عرض التفاصيل','شوف التفاصيل'],
  noPin:['Map location unavailable','Localisation cartographique indisponible','الموقع على الخريطة غير متاح','الموقع فالخريطة ما معروفش'],
  estimate:['Estimate per visitor','Budget indicatif par personne','تقدير للشخص','تقدير للشخص'],
  ticket:['Per ticket','Par billet','للتذكرة','للتذكرة'],
  unknown:['Price unavailable','Prix indisponible','السعر غير متاح','الثمن ما معروفش'],
  hours:['Verified hours','Horaires vérifiés','ساعات عمل مؤكدة','الوقت المؤكد'],
  noHours:['Hours unverified','Horaires non vérifiés','لم تتأكد ساعات العمل','وقت الخدمة ما تأكدش'],
  noTime:['Time unavailable','Heure indisponible','الوقت غير متاح','الساعة ما معروفةش'],
  quiet:['Quiet seating is unverified.','Le calme sur place reste à vérifier.','الجلوس في مكان هادئ غير مؤكد.','الهدوء ما مؤكدش.'],
  group:['Group seating is unverified.','Les places pour un groupe restent à vérifier.','توافر مقاعد للمجموعات غير مؤكد.','بلايص للمجموعة ما مؤكدينش.'],
  none:['No confirmed matches','Aucun résultat confirmé','لا توجد نتائج مؤكدة','ما لقيناش نتيجة مؤكدة'],
  loading:['Looking through the Casablanca catalog…','Recherche dans le catalogue de Casablanca…','جار البحث في دليل الدار البيضاء…','كنقلبو فدليل كازا…'],
  pick:['Our first suggestion','Notre première suggestion','اقتراحنا الأول','أول اقتراح'],
  anyDate:['Try any date','Élargir à toutes les dates','البحث في كل التواريخ','قلّب فجميع التواريخ'],
  anyBudget:['Remove budget limit','Retirer le plafond de prix','إزالة حد السعر','حيّد حد الثمن'],
  anyArea:['Search all neighborhoods','Explorer tous les quartiers','البحث في كل الأحياء','قلّب فجميع الأحياء'],
  cheap:['Something cheaper','Moins cher','أرخص','شي حاجة رخيصة'],
  clarify:['Which category or neighborhood interests you?','Quelle catégorie ou quel quartier préférez-vous ?','أي فئة أو حي تفضل؟','شنو النوع ولا الحي اللي بغيتي؟'],
  max:['What is your maximum budget in MAD?','Quel est votre budget maximum en MAD ?','ما ميزانيتك القصوى بالدرهم؟','شحال الميزانية بالدرهم؟'],
  food:['Restaurant','Restaurant','مطعم','مطعم'],cafe:['Café','Café','مقهى','قهوة'],
  museum:['Museum','Musée','متحف','متحف'],park:['Park','Parc','حديقة','حديقة'],beach:['Beach','Plage','شاطئ','شاطئ'],
  concert:['Concert','Concert','حفل موسيقي','حفلة'],entertainment:['Activity','Activité','نشاط','نشاط'],
  attraction:['Attraction','Site à visiter','معلم سياحي','بلاصة للزيارة'],shopping:['Shopping','Shopping','تسوق','تسوق'],
  dayUnknown:['Opening unconfirmed for','Ouverture non confirmée le','الفتح غير مؤكد يوم','ما تأكدش واش محلول نهار'],
  located:['Catalog match','Lieu répertorié','مدرج في الدليل','مسجل فالدليل'],
  below:['Starting below','Prix de départ inférieur à','السعر أقل من','الثمن أقل من'],
  unavailable:['Search unavailable. Please retry.','Recherche indisponible. Réessayez.','تعذّر البحث، حاول مجدداً.','عاود حاول.'],
};
export function copy(lang='en') {
  const pos = Math.max(0,['en','fr','ar','darija'].indexOf(lang));
  return key => phrases[key]?.[pos] || key;
}
export function category(card,t){return t(card.category==='restaurant'?'food':card.category);}
export function budget(card,t){
  if(card.low==null) return t('unknown');
  const range=card.high!=null && card.high!==card.low ? '–'+card.high : '';
  return `${card.low}${range} MAD · ${card.estimated?t('estimate'):card.kind==='event'?t('ticket'):''}`;
}
export function localDate(value,lang){
  if(!value) return '';
  return new Intl.DateTimeFormat(({en:'en-GB',fr:'fr-FR',ar:'ar-MA',darija:'ar-MA'})[lang]||'en-GB',{weekday:'short',day:'numeric',month:'short',year:'numeric',timeZone:'UTC'}).format(new Date(value+'T12:00:00Z'));
}
export function matchReason(card,ctx,t){
  if(ctx.language==='en') return card.reason;
  const facts=[category(card,t),card.location];
  if(card.day_hours) facts.push(t('hours')+' '+card.day_hours);
  else if(card.date) facts.push(localDate(card.date,ctx.language));
  if(ctx.budget!=null && card.low!=null) facts.push(budget(card,t));
  return t('located')+' · '+facts.filter(Boolean).join(' · ')+'.';
}
export function answerFor(reply,t){
  if(reply.grounded) return reply.answer;
  const c=reply.context, first=reply.cards[0], q=c.topic;
  if(!first){
    if(reply.answer.includes('maximum'))return t('max');
    if(!reply.broaden && !reply.answer.includes('No matching'))return c.language==='en'?reply.answer:t('clarify');
    return [t('none'),c.topic,c.area,c.start && localDate(c.start,c.language),c.end!==c.start && localDate(c.end,c.language),c.budget!=null && ('≤ '+c.budget+' MAD'),c.cheaper_than!=null && (t('below')+' '+c.cheaper_than+' MAD')].filter(Boolean).join(' · ');
  }
  const pieces=[t('pick')+' — '+first.name+'.'];
  if(reply.specific && /prix|price|cost|tarif|combien|ثمن/i.test(q)) pieces.push(budget(first,t)+'.');
  else if(first.day_hours || (reply.specific && /open|hours|horaire|ouvert|ساعة/i.test(q))) pieces.push(first.hours_verified?t('hours')+' · '+(first.day_hours||first.hours):t('noHours'));
  else pieces.push(matchReason(first,c,t));
  if(/quiet|calme|هادئ|هادي/i.test(q)) pieces.push(t('quiet'));
  if(/friends|amis|صحاب/i.test(q)) pieces.push(t('group'));
  return pieces.join(' ');
}
