// Pilot-only faults, fixed before any proposal was opened. No-op outside the isolated server process.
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
    'delete-airport-noop': () => { const Airport = load('models/AirportModel'); replace(P, 'deleteAirport', async (q, r) => {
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
  };
  if (!faults[id]) throw new Error('unknown pilot fault'); faults[id]();
}
