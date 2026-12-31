// Public faults for development. The first nine were fixed before any proposal was opened. No-op outside the isolated server process.
const path = require('node:path');
const id = process.env.PILOT_FAULT;
if (id && (process.argv[1] || '').endsWith('server.js')) {
  if (process.env.APITEST_ISOLATED_MONGO_VERIFIED !== 'true' || new URL(process.env.MONGO_URI).port === '27017')
    throw new Error('isolated environment required');
  const load = n => require(path.join(process.cwd(), n));
  const after = (ctrl, name, hook) => {
    const original = ctrl[name];
    ctrl[name] = async (req, res) => {
      const json = res.json.bind(res);
      res.json = async body => json(await hook(req, res, body).catch(() => null) || body);
      return original(req, res);
    };
  };
  // Outside the seeded behaviour a fault must act like the original, including on input the
  // original rejects. Without this a malformed ID crashed the server, which is another defect.
  const replace = (ctrl, name, handler) => {
    const original = ctrl[name];
    ctrl[name] = async (req, res) => {
      try { return await handler(req, res, original); }
      catch (error) { if (!res.headersSent) return original(req, res); }
    };
  };
  const B = load('controllers/BookingController'), F = load('controllers/FlightController');
  const A = load('controllers/AircraftController'), P = load('controllers/AirportController');
  const Booking = load('models/BookingModel'), Flight = load('models/FlightModel'), User = load('models/UserModel');
  const Aircraft = load('models/AircraftModel');
  const U = load('controllers/UserController'), G = load('controllers/PassengerController');
  const S = load('controllers/StatisticsController'), C = load('controllers/ContentController');
  const Airport = load('models/AirportModel'), Passenger = load('models/PassengerModel');
  const Content = load('models/ContentModel');
  const plain = value => JSON.parse(JSON.stringify(value));
  const faults = {
    'price-ignores-count': () => after(B, 'createBooking', async (q, r, b) => {
      if (r.statusCode === 201) { b.booking.totalPrice /= b.booking.passengerCount;
        await Booking.updateOne({ _id: b.booking._id }, { $set: { totalPrice: b.booking.totalPrice } }); } }),
    'no-seat-hold': () => after(B, 'createBooking', async (q, r, b) => {
      if (r.statusCode === 201) await Flight.updateOne({ _id: b.booking.flightID },
        { $inc: { [`flightClass.${b.booking.flightClass}.seatsAvailable`]: b.booking.passengerCount } }); }),
    'accept-count-mismatch': () => replace(B, 'createBooking', (q, r, o) => {
      if (Array.isArray(q.body.passengerIDs) && q.body.passengerIDs.length) q.body.passengerCount = q.body.passengerIDs.length;
      return o(q, r); }),
    'accept-bad-times': () => replace(F, 'createFlight', (q, r, o) => {
      const d = new Date(q.body.departureTime), a = new Date(q.body.arrivalTime);
      if (a <= d) q.body.arrivalTime = new Date(+d + 3600000).toISOString(); return o(q, r); }),
    'delete-airport-noop': () => { replace(P, 'deleteAirport', async (q, r) => {
      const airport = await Airport.findById(q.params.id);
      return airport ? r.status(200).json({ message: 'Airport deleted successfully', airport })
        : r.status(404).json({ message: 'Airport not found' }); }); },
    'update-aircraft-lost': () => replace(A, 'updateAircraft', async (q, r, o) => {
      const doc = await Aircraft.findById(q.params.id).lean();
      const invalid = doc && new Aircraft({ ...doc, ...q.body }).validateSync();
      if (Object.values(invalid?.errors || {}).some(e => e.name === 'CastError')) return o(q, r);
      return doc ? r.status(200).json({ message: 'Aircraft updated successfully', aircraft: { ...doc, ...q.body } })
        : r.status(404).json({ message: 'Aircraft not found' }); }),
    'update-booking-stale-price': () => replace(B, 'updateBooking', async (q, r, o) => {
      const before = await Booking.findById(q.params.id).lean(); const json = r.json.bind(r);
      r.json = async b => { if (r.statusCode === 200 && before) { b.booking.totalPrice = before.totalPrice;
        await Booking.updateOne({ _id: before._id }, { $set: { totalPrice: before.totalPrice } }); } return json(b); };
      return o(q, r); }),
    'user-link-missing': () => after(B, 'createBooking', async (q, r, b) => {
      if (r.statusCode === 201) await User.updateOne({ _id: b.booking.userID }, { $pull: { bookings: b.booking._id } }); }),
    'search-wrong-destination': () => after(F, 'searchFlights', async (q, r, b) => {
      if (r.statusCode === 200 && Array.isArray(b) && b.length) { const x = JSON.parse(JSON.stringify(b));
        x[x.length - 1].arrivalAirportDetails.city = 'Elsewhere'; return x; } }),

    // Second batch, written on 2026-12-31 for the evaluation, three or four per category of the
    // guide for hidden faults. ../evaluation/faults.py holds a reference test for each.
    // Wrong status
    'cancel-unknown-booking-ok': () => after(B, 'deleteBooking', async (q, r) => {
      if (r.statusCode === 404) { r.status(200); return { message: 'Booking deleted successfully' }; } }),
    'create-airport-says-200': () => after(P, 'createAirport', async (q, r) => {
      if (r.statusCode === 201) r.status(200); }),
    'unknown-flight-empty-200': () => after(F, 'getFlightById', async (q, r) => {
      if (r.statusCode === 404) { r.status(200); return {}; } }),
    // Wrong response structure
    'flight-without-classes': () => after(F, 'getFlightById', async (q, r, b) => {
      if (r.statusCode === 200) { const { flightClass, ...rest } = plain(b); return rest; } }),
    'revenue-as-text': () => after(S, 'getStatistics', async (q, r, b) => {
      if (r.statusCode === 200) return { ...b, totalRevenue: String(b.totalRevenue) }; }),
    'user-bookings-as-count': () => after(U, 'getUserById', async (q, r, b) => {
      if (r.statusCode === 200) { const x = plain(b); return { ...x, bookings: x.bookings.length }; } }),
    // Missing input validation
    'duplicate-airport-code': () => replace(P, 'createAirport', async (q, r, o) => {
      const { code, name, city } = q.body;
      if (!code || !name || !city || !await Airport.findOne({ code })) return o(q, r);
      await Airport.collection.dropIndexes(); // The original also has a unique index.
      const airport = await new Airport({ code, name, city }).save();
      return r.status(201).json({ message: 'Airport created successfully', airport }); }),
    'passenger-any-email': () => replace(G, 'createPassenger', async (q, r, o) => {
      const { name, email } = q.body;
      if (!name || typeof email !== 'string' || !email || /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) return o(q, r);
      const passenger = await new Passenger({ name, email }).save();
      return r.status(201).json({ message: 'Passenger created successfully', passenger }); }),
    'rename-to-taken-username': () => replace(U, 'updateUser', async (q, r, o) => {
      const taken = q.body.username && await User.findOne({ username: q.body.username });
      const user = await User.findById(q.params.id);
      if (!taken || !user || String(taken._id) === String(user._id)) return o(q, r);
      const { username, name, role } = q.body;
      await User.updateOne({ _id: user._id }, { $set: { username, ...(name && { name }), ...(role && { role }) } });
      return r.status(200).json({ message: 'User updated successfully', user: await User.findById(user._id) }); }),
    'login-any-password': () => replace(U, 'loginUser', async (q, r, o) => {
      const user = q.body.password && await User.findOne({ username: String(q.body.username || '') });
      return user ? r.status(200).json({ message: 'Login successful',
        user: { userId: user._id, name: user.name, role: user.role } }) : o(q, r); }),
    // Wrong computation
    'statistics-count-off': () => after(S, 'getStatistics', async (q, r, b) => {
      if (r.statusCode === 200) return { ...b, totalUsers: b.totalUsers + 1 }; }),
    'search-ignores-seats': () => replace(F, 'searchFlights', (q, r, o) => {
      if (q.body.passengerCount > 1) q.body.passengerCount = 1; return o(q, r); }),
    'class-change-single-price': () => after(B, 'updateBooking', async (q, r, b) => {
      if (r.statusCode === 200 && q.body.flightClass && b.booking.passengerCount > 1) {
        b.booking.totalPrice /= b.booking.passengerCount;
        await Booking.updateOne({ _id: b.booking._id }, { $set: { totalPrice: b.booking.totalPrice } }); } }),
    // Wrong state
    'delete-user-noop': () => replace(U, 'deleteUser', async (q, r, o) => {
      const user = await User.findById(q.params.id);
      return user ? r.status(200).json({ message: 'User deleted successfully', user }) : o(q, r); }),
    'flight-status-lost': () => replace(F, 'updateFlight', async (q, r, o) => {
      const before = await Flight.findById(q.params.id).lean(); const json = r.json.bind(r);
      r.json = async b => { if (r.statusCode === 200 && before)
        await Flight.updateOne({ _id: before._id }, { $set: { flightStatus: before.flightStatus } }); return json(b); };
      return o(q, r); }),
    'move-keeps-old-seats': () => replace(B, 'updateBooking', async (q, r, o) => {
      const before = await Booking.findById(q.params.id).lean(); const json = r.json.bind(r);
      r.json = async b => { if (r.statusCode === 200 && before && String(before.flightID) !== String(b.booking.flightID))
        await Flight.updateOne({ _id: before.flightID },
          { $inc: { [`flightClass.${before.flightClass}.seatsAvailable`]: -before.passengerCount } }); return json(b); };
      return o(q, r); }),
    'cancel-keeps-user-link': () => replace(B, 'deleteBooking', async (q, r, o) => {
      const before = await Booking.findById(q.params.id).lean(); const json = r.json.bind(r);
      r.json = async b => { if (r.statusCode === 200 && before)
        await User.updateOne({ _id: before.userID }, { $addToSet: { bookings: before._id } }); return json(b); };
      return o(q, r); }),
    'content-change-lost': () => replace(C, 'updateContent', async (q, r, o) => {
      const before = await Content.findById(q.params.id).lean(); const json = r.json.bind(r);
      r.json = async b => { if (r.statusCode === 200 && before) await Content.replaceOne({ _id: before._id }, before); return json(b); };
      return o(q, r); }),
    // Exposed data
    'login-returns-hash': () => after(U, 'loginUser', async (q, r, b) => {
      if (r.statusCode === 200) { const user = await User.findById(b.user.userId).lean();
        return { ...b, user: { ...b.user, password: user.password } }; } }),
    'user-bookings-of-everyone': () => replace(B, 'getUserBookings', async (q, r, o) => {
      const own = await User.findById(q.params.userID);
      return own && !q.query.type ? r.status(200).json(await Booking.find()) : o(q, r); }),
    'passenger-list-shows-bookings': () => after(G, 'getAllPassengers', async (q, r, b) => {
      if (r.statusCode === 200) { const all = await Booking.find().lean();
        return plain(b).map(p => ({ ...p, bookings: all.filter(x => x.passengers.map(String).includes(p._id)) })); } }),
  };
  if (!faults[id]) throw new Error('unknown pilot fault'); faults[id]();
}
