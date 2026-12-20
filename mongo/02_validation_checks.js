// =====================================================================
// 02_validation_checks.js  -  the SAME data-quality checks run inside
// MongoDB on the raw collections (before) and the clean ones (after)
// Run:  mongosh --quiet --file mongo/02_validation_checks.js
// =====================================================================
// --- paths + output capture (works with mongosh --file, load() and Compass's shell) ---
const BASE = (typeof __dirname !== 'undefined' ? __dirname + '/..' : '.');
const OUT_LINES = [];
const fmt = (x) => { try { return require('util').inspect(x, { depth: 8, colors: false, breakLength: 100 }); }
                     catch (e) { return EJSON.stringify(x, null, 2, { relaxed: true }); } };
const log = (...a) => { OUT_LINES.push(a.join(' ')); print(...a); };
const logjson = (x) => { OUT_LINES.push(fmt(x)); printjson(x); };
const saveOutput = (name) => require('fs').writeFileSync(`${BASE}/outputs/${name}`, OUT_LINES.join('\n') + '\n');
db = db.getSiblingDB('cityreads_library');

const ISO_TEXT = /^\d{4}-\d{2}-\d{2}$/;
const SNAPSHOT = new Date('2025-07-01T00:00:00Z');
const PRICE_OUTLIER = 3190;            // Q3 + 3 x IQR of book prices (computed in clean_data.py)

// helpers -------------------------------------------------------------
const n = (coll, filter) => db.getCollection(coll).countDocuments(filter);
const agg = (coll, pipeline) => {
  const r = db.getCollection(coll).aggregate([...pipeline, { $count: 'n' }]).toArray();
  return r.length ? r[0].n : 0;
};
// number of documents that belong to a group with more than one member
const dupDocs = (coll, key) => {
  const r = db.getCollection(coll).aggregate([
    { $group: { _id: key, n: { $sum: 1 } } },
    { $match: { n: { $gt: 1 } } },
    { $group: { _id: null, docs: { $sum: '$n' } } }]).toArray();
  return r.length ? r[0].docs : 0;
};
// a field that is neither a real Date nor ISO text (YYYY-MM-DD)
const badDate = (f) => ({ [f]: { $ne: null }, $nor: [{ [f]: { $type: 'date' } }, { [f]: { $regex: ISO_TEXT } }] });

function runChecks(stage) {
  const M = stage === 'raw' ? 'raw_members' : 'members';
  const B = stage === 'raw' ? 'raw_books' : 'books';
  const L = stage === 'raw' ? 'raw_loans' : 'loans';
  const dated = stage === 'clean';       // date arithmetic needs real Date values
  const r = {};

  // ---------------- members
  r['M1 duplicate person (same e-mail, ignoring case/spaces)'] =
    dupDocs(M, { $toLower: { $trim: { input: '$email' } } });
  r['M2 e-mail malformed'] = n(M, { email: { $not: { $regex: /^[a-z0-9._]+@[a-z0-9.-]+\.[a-z]{2,}$/ } } });
  r['M3 memberType not allowed'] = n(M, { memberType: { $nin: ['student', 'adult', 'senior'] } });
  r['M4 phone not stored as text'] = n(M, { phone: { $ne: null, $not: { $type: 'string' } } });
  r['M5 phone missing (VALID: not given)'] = n(M, { phone: null });
  r['M6 joinDate not a date / non-ISO text'] = n(M, badDate('joinDate'));
  r['M7 name has extra spaces'] = n(M, { name: { $regex: /^\s|\s$|\s{2}/ } });

  // ---------------- books
  r['B1 duplicate ISBN'] = dupDocs(B, '$isbn');
  r['B2 genre not allowed'] = n(B, { genre: { $nin: ['Fiction', 'Science Fiction', 'Mystery', 'Biography',
    'History', 'Science', 'Children', 'Self-Help', 'Technology', 'Poetry'] } });
  r['B3 price stored as text'] = n(B, { price: { $type: 'string' } });
  r['B4 price negative'] = n(B, { price: { $lt: 0 } });
  r['B5 price missing (VALID: unknown)'] = n(B, { price: null });
  r[`B6 price outlier > ${PRICE_OUTLIER} (INVESTIGATE)`] = n(B, { price: { $gt: PRICE_OUTLIER } });
  r['B7 publishedYear in the future'] = n(B, { publishedYear: { $gt: 2025 } });
  r['B8 title has extra spaces'] = n(B, { title: { $regex: /^\s|\s$|\s{2}/ } });

  // ---------------- loans
  r['L1 duplicate loan (member + copy + issueDate)'] =
    dupDocs(L, { m: { $toUpper: '$memberId' }, c: '$copyId', i: '$issueDate' });
  r['L2 memberId with no matching member'] = agg(L, [
    { $lookup: { from: M, localField: 'memberId', foreignField: '_id', as: 'm' } },
    { $match: { m: { $size: 0 } } }]);
  r['L3 bookId with no matching book'] = agg(L, [
    { $lookup: { from: B, localField: 'bookId', foreignField: '_id', as: 'b' } },
    { $match: { b: { $size: 0 } } }]);
  r['L4 copyId is not a copy of that book'] = agg(L, [
    { $lookup: { from: B, localField: 'bookId', foreignField: '_id', as: 'b' } },
    { $unwind: '$b' },
    { $match: { $expr: { $not: { $in: ['$copyId', '$b.copies.copyId'] } } } }]);
  r['L5 issueDate not a date / non-ISO text'] = n(L, badDate('issueDate'));
  r['L6 returnDate not a date / non-ISO text'] = n(L, badDate('returnDate'));
  r['L7 dueDate missing'] = n(L, { dueDate: null });
  r['L8 status not allowed'] = n(L, { status: { $nin: ['returned', 'on_loan', 'overdue'] } });
  r['L9 fine stored as text'] = n(L, { fine: { $type: 'string' } });
  r['L10 fine negative'] = n(L, { fine: { $lt: 0 } });
  r['L11 returnDate missing (VALID: still on loan)'] = n(L, { returnDate: null });
  r['L12 more than 2 renewals'] = n(L, { 'renewals.2': { $exists: true } });

  if (dated) {   // checks that need real Date values (only meaningful after cleaning)
    r['L13 returnDate before issueDate (unflagged)'] = n(L, { returnDate: { $ne: null },
      qualityFlags: { $ne: 'return_before_issue' }, $expr: { $lt: ['$returnDate', '$issueDate'] } });
    r['L14 ...retained with qualityFlag (INFO)'] = n(L, { qualityFlags: 'return_before_issue' });
    r['L15 issueDate outside Jan-Jun 2025'] = n(L, { $or: [
      { issueDate: { $lt: new Date('2025-01-01') } }, { issueDate: { $gt: new Date('2025-06-30') } }] });
    r['L16 dueDate disagrees with policy'] = n(L, { $expr: { $ne: ['$dueDate', { $dateAdd: {
      startDate: '$issueDate', unit: 'day',
      amount: { $add: [14, { $multiply: [7, { $size: '$renewals' }] }] } } }] } });
    r['L17 fine disagrees with policy (INR 5/day late)'] = n(L, {
      qualityFlags: { $ne: 'return_before_issue' },
      $expr: { $ne: ['$fine', { $cond: [{ $eq: ['$returnDate', null] }, 0,
        { $multiply: [5, { $max: [0, { $dateDiff: { startDate: '$dueDate', endDate: '$returnDate', unit: 'day' } }] }] }] }] } });
    r['L18 status contradicts dates'] = n(L, { $expr: { $ne: ['$status', { $switch: { branches: [
      { case: { $ne: ['$returnDate', null] }, then: 'returned' },
      { case: { $lt: ['$dueDate', SNAPSHOT] }, then: 'overdue' }], default: 'on_loan' } }] } });
    r['L19 same copy on two overlapping loans'] = agg(L, [
      { $match: { qualityFlags: { $ne: 'return_before_issue' } } },
      { $lookup: { from: L, let: { c: '$copyId', i: '$issueDate', id: '$_id' }, pipeline: [
        { $match: { $expr: { $and: [
          { $eq: ['$copyId', '$$c'] }, { $ne: ['$_id', '$$id'] },
          { $lte: ['$issueDate', '$$i'] },
          { $or: [{ $eq: ['$returnDate', null] }, { $gte: ['$returnDate', '$$i'] }] }] } } },
        { $match: { qualityFlags: { $ne: 'return_before_issue' } } }], as: 'clash' } },
      { $match: { 'clash.0': { $exists: true } } }]);
  }
  return r;
}

const before = runChecks('raw');
const after = runChecks('clean');
log('CHECK'.padEnd(58) + 'BEFORE'.padStart(8) + 'AFTER'.padStart(8));
log('-'.repeat(74));
for (const k of Object.keys(after)) {
  const b = k in before ? String(before[k]) : 'n/a*';
  log(k.padEnd(58) + b.padStart(8) + String(after[k]).padStart(8));
}
log('\n* n/a: needs real Date values, which only exist after cleaning; the same rule was');
log('  checked on the raw export in Python (outputs/validation_before.csv).');
log('VALID / INFO / INVESTIGATE rows are not errors: they document allowed missing values,');
log('flagged records and genuine outliers.');
saveOutput('02_validation_output.txt');
