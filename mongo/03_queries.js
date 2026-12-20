// =====================================================================
// 03_queries.js  -  MongoDB basics on the CLEAN collections
//   Part A: filters, projections, sorting, counts, embedded data
//   Part B: relationship-aware queries (embedded + referenced design)
// Run:  mongosh --quiet --file mongo/03_queries.js > outputs/query_output.txt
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
const show = (title, result) => {
  log('\n' + '='.repeat(70) + '\n' + title + '\n' + '='.repeat(70));
  if (Array.isArray(result)) result.forEach(d => logjson(d)); else logjson(result);
};

// ------------------------------------------------------------- PART A
// Q1  Counts per collection
show('Q1  Number of documents in each collection', {
  members: db.members.countDocuments(),
  books: db.books.countDocuments(),
  loans: db.loans.countDocuments(),
  loans_rejected: db.loans_rejected.countDocuments()
});

// Q2  Filter on an EMBEDDED field (dot notation) + projection + sort
show('Q2  Student members living in Kothrud (name, e-mail, join date), A-Z',
  db.members.find(
    { memberType: 'student', 'address.area': 'Kothrud' },
    { _id: 1, name: 1, email: 1, joinDate: 1 }
  ).sort({ name: 1 }).toArray());

// Q3  Range filter + sort descending + limit
show('Q3  Five newest Science Fiction books published after 2015',
  db.books.find(
    { genre: 'Science Fiction', publishedYear: { $gt: 2015 } },
    { _id: 0, title: 1, publishedYear: 1, price: 1 }
  ).sort({ publishedYear: -1, title: 1 }).limit(5).toArray());

// Q4  Counting with a filter, and the meaning of null
show('Q4  Members by phone availability (null = member chose not to give one)', {
  withPhone: db.members.countDocuments({ phone: { $ne: null } }),
  withoutPhone: db.members.countDocuments({ phone: null })
});

// Q5  Overdue loans, oldest due date first
show('Q5  Count of overdue loans, and the 5 that are most overdue',
  {
    overdueCount: db.loans.countDocuments({ status: 'overdue' }),
    oldest: db.loans.find({ status: 'overdue' },
      { _id: 1, memberId: 1, copyId: 1, dueDate: 1 }).sort({ dueDate: 1, _id: 1 }).limit(5).toArray()
  });

// Q6  distinct + count of late returns
show('Q6  Distinct genres in the catalogue, and how many loans were returned late (fine > 0)', {
  genres: db.books.distinct('genre').sort(),
  lateReturns: db.loans.countDocuments({ fine: { $gt: 0 } })
});

// Q7  Query INSIDE an embedded array ($elemMatch) + positional projection
show('Q7  Books that have a WORN copy on shelf A1-A6 (only the matching copy shown)',
  db.books.find(
    { copies: { $elemMatch: { condition: 'worn', shelf: { $regex: /^A/ } } } },
    { _id: 1, title: 1, 'copies.$': 1 }
  ).sort({ _id: 1 }).toArray());

// Q8  Embedded authors array: all books by one author
show('Q8  Books written (or co-written) by "Joseph Joshi", newest first',
  db.books.find({ 'authors.name': 'Joseph Joshi' },
    { _id: 0, title: 1, publishedYear: 1, authors: 1 }).sort({ publishedYear: -1, title: 1 }).toArray());

// Q9  Group + count
show('Q9  Loans by status',
  db.loans.aggregate([
    { $group: { _id: '$status', loans: { $sum: 1 } } },
    { $sort: { loans: -1 } }]).toArray());

// Q10 Size of an embedded array
show('Q10 Books with 4 or more physical copies',
  db.books.aggregate([
    { $project: { title: 1, copyCount: { $size: '$copies' } } },
    { $match: { copyCount: { $gte: 4 } } },
    { $sort: { copyCount: -1, _id: 1 } }]).toArray());

// ------------------------------------------------------------- PART B
// R1  Reference -> join: overdue loans with member name and book title
show('R1  Overdue loans with WHO has the book and WHICH book (top 5 by due date)',
  db.loans.aggregate([
    { $match: { status: 'overdue' } },
    { $sort: { dueDate: 1, _id: 1 } }, { $limit: 5 },
    { $lookup: { from: 'members', localField: 'memberId', foreignField: '_id', as: 'member' } },
    { $lookup: { from: 'books', localField: 'bookId', foreignField: '_id', as: 'book' } },
    { $unwind: '$member' }, { $unwind: '$book' },
    { $project: { _id: 1, dueDate: 1, member: '$member.name', phone: '$member.phone',
                  title: '$book.title', copyId: 1 } }]).toArray());

// R2  One member's borrowing history (member M0034 was merged with duplicate M0153)
show('R2  Borrowing history of member M0034 (includes loans first recorded under duplicate id M0153)',
  db.members.aggregate([
    { $match: { _id: 'M0034' } },
    { $lookup: { from: 'loans', let: { mid: '$_id' }, as: 'loans',
                 pipeline: [{ $match: { $expr: { $eq: ['$memberId', '$$mid'] } } },
                            { $sort: { issueDate: 1, _id: 1 } },
                            { $lookup: { from: 'books', localField: 'bookId', foreignField: '_id', as: 'b' } },
                            { $project: { _id: 1, issueDate: 1, status: 1, fine: 1,
                                          title: { $first: '$b.title' } } }] } },
    { $project: { name: 1, formerIds: 1, totalLoans: { $size: '$loans' },
                  totalFine: { $sum: '$loans.fine' }, loans: 1 } }]).toArray());

// R3  Most borrowed titles (group on the reference, then fetch the book)
show('R3  Five most borrowed titles',
  db.loans.aggregate([
    { $group: { _id: '$bookId', timesBorrowed: { $sum: 1 } } },
    { $sort: { timesBorrowed: -1, _id: 1 } }, { $limit: 5 },
    { $lookup: { from: 'books', localField: '_id', foreignField: '_id', as: 'book' } },
    { $project: { timesBorrowed: 1, title: { $first: '$book.title' }, genre: { $first: '$book.genre' } } }
  ]).toArray());

// R4  Loans and fines by member type (needs the member document for each loan)
show('R4  Loans, late returns and fines collected by member type',
  db.loans.aggregate([
    { $lookup: { from: 'members', localField: 'memberId', foreignField: '_id', as: 'm' } },
    { $unwind: '$m' },
    { $group: { _id: '$m.memberType', loans: { $sum: 1 },
                lateReturns: { $sum: { $cond: [{ $gt: ['$fine', 0] }, 1, 0] } },
                totalFineINR: { $sum: '$fine' } } },
    { $sort: { loans: -1 } }]).toArray());

// R5  Anti-join: members who never borrowed in Jan-Jun 2025
show('R5  Active members with NO loans in the period',
  db.members.aggregate([
    { $match: { status: 'active' } },
    { $lookup: { from: 'loans', localField: '_id', foreignField: 'memberId', as: 'l' } },
    { $match: { l: { $size: 0 } } },
    { $project: { name: 1, memberType: 1, joinDate: 1 } }, { $sort: { _id: 1 } }]).toArray());

// R6  Embedded copies + referenced loans: availability of each copy of one title
show('R6  Availability of every copy of B0009 (embedded copies joined with open loans)',
  db.books.aggregate([
    { $match: { _id: 'B0009' } },
    { $unwind: '$copies' },
    { $lookup: { from: 'loans', let: { cid: '$copies.copyId' }, as: 'open',
                 pipeline: [{ $match: { $expr: { $and: [{ $eq: ['$copyId', '$$cid'] },
                                                        { $eq: ['$returnDate', null] }] } } }] } },
    { $project: { _id: 0, title: 1, copyId: '$copies.copyId', shelf: '$copies.shelf',
                  available: { $eq: [{ $size: '$open' }, 0] },
                  onLoanTo: { $first: '$open.memberId' } } }]).toArray());

// R7  Genre popularity: loans per genre (join each loan to its book)
show('R7  Loans per genre',
  db.loans.aggregate([
    { $lookup: { from: 'books', localField: 'bookId', foreignField: '_id', as: 'b' } },
    { $group: { _id: { $first: '$b.genre' }, loans: { $sum: 1 } } },
    { $sort: { loans: -1, _id: 1 } }]).toArray());

// R8  Records kept for transparency: flagged loans and the rejected (orphan) loans
show('R8  Loans retained with a quality flag, and loans rejected for broken references', {
  flagged: db.loans.find({ qualityFlags: { $exists: true } },
    { _id: 1, issueDate: 1, returnDate: 1, qualityFlags: 1 }).sort({ _id: 1 }).toArray(),
  rejected: db.loans_rejected.find({}, { _id: 1, memberId: 1, bookId: 1, rejectReason: 1 })
    .sort({ _id: 1 }).toArray()
});
saveOutput('query_output.txt');
