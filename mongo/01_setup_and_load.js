// =====================================================================
// 01_setup_and_load.js  -  create the database, collections, validators
//                          and indexes, then insert the raw and clean data
// Run from the project folder:
//     mongosh --quiet --file mongo/01_setup_and_load.js
// Database: cityreads_library  (synthetic data - see report section 1)
// =====================================================================
// --- paths + output capture (works with mongosh --file, load() and Compass's shell) ---
const BASE = (typeof __dirname !== 'undefined' ? __dirname + '/..' : '.');
const OUT_LINES = [];
const fmt = (x) => { try { return require('util').inspect(x, { depth: 8, colors: false, breakLength: 100 }); }
                     catch (e) { return EJSON.stringify(x, null, 2, { relaxed: true }); } };
const log = (...a) => { OUT_LINES.push(a.join(' ')); print(...a); };
const logjson = (x) => { OUT_LINES.push(fmt(x)); printjson(x); };
const saveOutput = (name) => require('fs').writeFileSync(`${BASE}/outputs/${name}`, OUT_LINES.join('\n') + '\n');
const fs = require('fs');
db = db.getSiblingDB('cityreads_library');
db.dropDatabase();                                   // start from a clean slate every run

const readJson = (path) => EJSON.parse(fs.readFileSync(path, 'utf8'));   // EJSON turns {"$date":..} into Date

// ---------------------------------------------------------------------
// 1. RAW collections (no validator) - exactly as exported, problems included
// ---------------------------------------------------------------------
for (const name of ['members', 'books', 'loans']) {
  const docs = readJson(`${BASE}/data/raw/${name}.json`);
  db.getCollection(`raw_${name}`).insertMany(docs);
}

// ---------------------------------------------------------------------
// 2. CLEAN collections with $jsonSchema validators (domain rules enforced
//    by the database itself, so bad data cannot be inserted later)
// ---------------------------------------------------------------------
db.createCollection('members', {
  validator: { $jsonSchema: {
    bsonType: 'object',
    required: ['_id', 'name', 'email', 'memberType', 'joinDate', 'address', 'status'],
    properties: {
      _id:        { bsonType: 'string', pattern: '^M[0-9]{4}$' },
      name:       { bsonType: 'string', minLength: 1 },
      email:      { bsonType: 'string', pattern: '^[a-z0-9._]+@[a-z0-9.-]+\\.[a-z]{2,}$' },
      phone:      { bsonType: ['string', 'null'], pattern: '^[6-9][0-9]{9}$' },
      memberType: { enum: ['student', 'adult', 'senior'] },
      joinDate:   { bsonType: 'date' },
      address:    { bsonType: 'object', required: ['area', 'city', 'pincode'],
                    properties: { pincode: { bsonType: 'string', pattern: '^[0-9]{6}$' } } },
      status:     { enum: ['active', 'suspended'] },
      formerIds:  { bsonType: 'array', items: { bsonType: 'string' } }
    } } },
  validationAction: 'error'
});

db.createCollection('books', {
  validator: { $jsonSchema: {
    bsonType: 'object',
    required: ['_id', 'isbn', 'title', 'authors', 'genre', 'copies'],
    properties: {
      _id:   { bsonType: 'string', pattern: '^B[0-9]{4}$' },
      isbn:  { bsonType: 'string', pattern: '^[0-9]{13}$' },
      title: { bsonType: 'string', minLength: 1 },
      authors: { bsonType: 'array', minItems: 1,
                 items: { bsonType: 'object', required: ['name'] } },
      genre: { enum: ['Fiction', 'Science Fiction', 'Mystery', 'Biography', 'History',
                      'Science', 'Children', 'Self-Help', 'Technology', 'Poetry'] },
      publishedYear: { bsonType: ['number', 'null'], minimum: 1450, maximum: 2025 },
      price: { bsonType: ['number', 'null'], minimum: 0 },
      copies: { bsonType: 'array', minItems: 1,
                items: { bsonType: 'object', required: ['copyId', 'shelf', 'condition'],
                         properties: { condition: { enum: ['good', 'fair', 'worn'] } } } }
    } } }
});

db.createCollection('loans', {
  validator: { $jsonSchema: {
    bsonType: 'object',
    required: ['_id', 'memberId', 'bookId', 'copyId', 'issueDate', 'dueDate',
               'status', 'fine', 'renewals'],
    properties: {
      _id:        { bsonType: 'string', pattern: '^L[0-9]{5}$' },
      memberId:   { bsonType: 'string', pattern: '^M[0-9]{4}$' },
      bookId:     { bsonType: 'string', pattern: '^B[0-9]{4}$' },
      copyId:     { bsonType: 'string' },
      issueDate:  { bsonType: 'date' },
      dueDate:    { bsonType: 'date' },
      returnDate: { bsonType: ['date', 'null'] },
      status:     { enum: ['returned', 'on_loan', 'overdue'] },
      fine:       { bsonType: 'number', minimum: 0 },
      renewals:   { bsonType: 'array', maxItems: 2,
                    items: { bsonType: 'object', required: ['renewedOn'] } }
    } } }
});

db.members.insertMany(readJson(`${BASE}/data/clean/members.json`));
db.books.insertMany(readJson(`${BASE}/data/clean/books.json`));
db.loans.insertMany(readJson(`${BASE}/data/clean/loans.json`));
db.loans_rejected.insertMany(readJson(`${BASE}/data/rejected/loans_rejected.json`));

// ---------------------------------------------------------------------
// 3. Indexes: uniqueness rules + fast look-ups along the references
// ---------------------------------------------------------------------
db.members.createIndex({ email: 1 }, { unique: true });
db.books.createIndex({ isbn: 1 }, { unique: true });
db.books.createIndex({ 'copies.copyId': 1 }, { unique: true });
db.loans.createIndex({ memberId: 1, copyId: 1, issueDate: 1 }, { unique: true });   // meaningful duplicate key
db.loans.createIndex({ memberId: 1 });
db.loans.createIndex({ bookId: 1 });
db.loans.createIndex({ copyId: 1, issueDate: 1 });
db.loans.createIndex({ status: 1, dueDate: 1 });

// ---------------------------------------------------------------------
// 4. Show what was loaded
// ---------------------------------------------------------------------
log('Collections and document counts');
for (const c of ['raw_members', 'raw_books', 'raw_loans', 'members', 'books', 'loans', 'loans_rejected']) {
  log(`  ${c.padEnd(16)} ${db.getCollection(c).countDocuments()}`);
}

// ---------------------------------------------------------------------
// 5. The validator in action: this (deliberately bad) loan must be rejected
// ---------------------------------------------------------------------
log('\nTrying to insert an invalid loan (status "Returned", negative fine, date as text):');
try {
  db.loans.insertOne({ _id: 'L99999', memberId: 'M0001', bookId: 'B0001', copyId: 'B0001-C1',
                       issueDate: '05/03/2025', dueDate: new Date('2025-03-19'), returnDate: null,
                       status: 'Returned', fine: -20, renewals: [] });
  log('  inserted (unexpected!)');
} catch (e) {
  log(`  REJECTED by validator -> ${e.code} ${e.codeName || ''}: ${e.errmsg || e.message}`);
}
saveOutput('01_setup_output.txt');
