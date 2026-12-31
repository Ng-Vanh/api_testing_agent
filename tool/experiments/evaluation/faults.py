"""Public faults with a reference test each. A fault counts only if its reference agrees with the
correct QAirline and disagrees with the faulty one (`run.py references` checks both).

They were written by the tool's developer, who knows what the tool can do. Conclusions need the
sealed faults; see README.md.
"""

import json
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
MUTANTS = ("booking-price", "cancel-seats", "passenger-shape")  # tool/fixtures/qairline-mutants.cjs


def step(name, operation, role="action", **request):
    return {"id": name, "operation_id": operation, "role": role, "request": request}


def status(name, *codes):
    return {"kind": "status", "step": name, "in": list(codes)}


def compare(left, op, right):
    return {"kind": "compare", "op": op, "left": left, "right": right}


def res(name, pointer):
    return {"response": [name, pointer]}


def req(name, pointer):
    return {"request": [name, pointer]}


def lit(value):
    return {"literal": value}


def fx(name):
    return {"fixture": name}


def out(name, pointer):
    return {"from": [name, pointer]}


NEW = {"generate": "unique"}
FLIGHT = {"path": {"id": fx("flight.id")}}


def book(count=2, name="book", role="setup", **changes):
    people = [fx("passenger.id"), fx("passenger2.id"), fx("passenger3.id")][:count]
    body = {
        "userID": fx("user.id"),
        "flightID": fx("flight.id"),
        "flightClass": "economy",
        "passengerCount": count,
        "passengerIDs": people,
    }
    return step(name, "createBooking", role, body=body | changes)


def flight(seats=100, name="flight", hours=2, **changes):
    body = {
        "flightCode": NEW,
        "departureAirport": fx("airport.id"),
        "arrivalAirport": fx("airport2.id"),
        "departureTime": "2027-03-01T01:00:00.000Z",
        "arrivalTime": f"2027-03-01T{1 + hours:02d}:00:00.000Z",
        "flightClass": {
            "economy": {"price": 500000, "seatsAvailable": seats},
            "business": {"price": 900000, "seatsAvailable": seats},
        },
        "aircraft": fx("aircraft.id"),
        "flightStatus": "Scheduled",
    }
    return step(name, "createFlight", "setup", body=body | changes)


def user(name="user"):
    return step(
        name,
        "createUser",
        "setup",
        body={"name": "Ref", "username": NEW, "password": {"generate": "password"}},
    )


def airport(name="airport", role="setup"):
    return step(name, "createAirport", role, body={"code": NEW, "name": "Ref", "city": "Ref"})


BOOKING = {"path": {"id": out("book", "/booking/_id")}}
ECONOMY = "/flightClass/economy/seatsAvailable"
USER = {"path": {"id": out("user", "/user/_id")}}
SEARCH = {
    "departureCity": res("from", "/airport/city"),
    "destinationCity": res("to", "/airport/city"),
}


def cities(count):
    body = {
        "departureCity": out("from", "/airport/city"),
        "destinationCity": out("to", "/airport/city"),
        "departureDate": "2027-03-01",
        "passengerCount": count,
    }
    return [
        step("from", "getAirport", "setup", path={"id": fx("airport.id")}),
        step("to", "getAirport", "setup", path={"id": fx("airport2.id")}),
        flight(seats=1),
        step("few", "searchFlights", body={**body, "passengerCount": 1}),
        step("many", "searchFlights", body=body),
    ]


@dataclass(frozen=True)
class Fault:
    category: str  # status, structure, validation, computation, state, exposure
    operation: str  # The only operation whose handler differs from the original.
    violates: str
    steps: list
    checks: list

    def reference(self, name):
        return {
            "id": "ref-" + name,
            "title": self.violates,
            "evidence": {"level": "structural"},
            "steps": self.steps,
            "checks": self.checks,
        }


FAULTS = {
    # First batch: 3 + 9 faults used while the tool was being built.
    "booking-price": Fault(
        "computation",
        "createBooking",
        "Tổng tiền bằng giá hạng ghế nhân số khách",
        [step("f", "getFlight", "setup", **FLIGHT), book(role="action")],
        [
            compare(
                res("book", "/booking/totalPrice"),
                "eq",
                {"mul": [lit(2), res("f", "/flightClass/economy/price")]},
            )
        ],
    ),
    "cancel-seats": Fault(
        "state",
        "deleteBooking",
        "Hủy vé hoàn đủ số ghế",
        [
            step("before", "getFlight", "setup", **FLIGHT),
            book(),
            step("cancel", "deleteBooking", **BOOKING),
            step("after", "getFlight", "observe", **FLIGHT),
        ],
        [status("cancel", 200), compare(res("after", ECONOMY), "eq", res("before", ECONOMY))],
    ),
    "passenger-shape": Fault(
        "structure",
        "listPassengers",
        "Danh sách hành khách là một mảng",
        [step("all", "listPassengers")],
        [{"kind": "exists", "step": "all", "pointer": "/0/_id"}, status("all", 200)],
    ),
    "price-ignores-count": Fault(
        "computation",
        "createBooking",
        "Tổng tiền bằng giá hạng ghế nhân số khách",
        [step("f", "getFlight", "setup", **FLIGHT), book(role="action")],
        [
            compare(
                res("book", "/booking/totalPrice"),
                "eq",
                {"mul": [lit(2), res("f", "/flightClass/economy/price")]},
            )
        ],
    ),
    "no-seat-hold": Fault(
        "state",
        "createBooking",
        "Đặt vé trừ số ghế còn lại",
        [
            step("before", "getFlight", "setup", **FLIGHT),
            book(role="action"),
            step("after", "getFlight", "observe", **FLIGHT),
        ],
        [compare(res("after", ECONOMY), "eq", {"sub": [res("before", ECONOMY), lit(2)]})],
    ),
    "accept-count-mismatch": Fault(
        "validation",
        "createBooking",
        "Số khách phải bằng số ID hành khách",
        [book(role="action", passengerCount=1)],
        [status("book", 400)],
    ),
    "accept-bad-times": Fault(
        "validation",
        "createFlight",
        "Giờ đến phải sau giờ đi",
        [flight(arrivalTime="2027-03-01T00:00:00.000Z")],
        [status("flight", 400)],
    ),
    "delete-airport-noop": Fault(
        "state",
        "deleteAirport",
        "Sân bay đã xóa thì không đọc được nữa",
        [
            airport(),
            step("drop", "deleteAirport", path={"id": out("airport", "/airport/_id")}),
            step("after", "getAirport", "observe", path={"id": out("airport", "/airport/_id")}),
        ],
        [status("drop", 200), status("after", 404)],
    ),
    "update-aircraft-lost": Fault(
        "state",
        "updateAircraft",
        "Giá trị đã sửa phải được lưu",
        [
            step("put", "updateAircraft", path={"id": fx("aircraft.id")}, body={"seats": 77}),
            step("after", "getAircraft", "observe", path={"id": fx("aircraft.id")}),
        ],
        [status("put", 200), compare(res("after", "/seats"), "eq", lit(77))],
    ),
    "update-booking-stale-price": Fault(
        "computation",
        "updateBooking",
        "Đổi hạng ghế thì tính lại tiền",
        [
            step("f", "getFlight", "setup", **FLIGHT),
            book(),
            step("put", "updateBooking", **BOOKING, body={"flightClass": "business"}),
        ],
        [
            compare(
                res("put", "/booking/totalPrice"),
                "eq",
                {"mul": [lit(2), res("f", "/flightClass/business/price")]},
            )
        ],
    ),
    "user-link-missing": Fault(
        "state",
        "createBooking",
        "Booking mới xuất hiện trong danh sách booking của user",
        [book(role="action"), step("u", "getUser", "observe", path={"id": fx("user.id")})],
        [
            {
                "kind": "contains",
                "step": "u",
                "list": "/bookings",
                "item": "",
                "right": res("book", "/booking/_id"),
            }
        ],
    ),
    "search-wrong-destination": Fault(
        "computation",
        "searchFlights",
        "Kết quả tìm kiếm đúng thành phố đến",
        cities(1),
        [
            {
                "kind": "forall",
                "step": "few",
                "list": "",
                "item": "/arrivalAirportDetails/city",
                "op": "eq",
                "right": SEARCH["destinationCity"],
            }
        ],
    ),
    # Second batch, written for the evaluation.
    "cancel-unknown-booking-ok": Fault(
        "status",
        "deleteBooking",
        "Hủy booking không tồn tại trả 404",
        [step("cancel", "deleteBooking", path={"id": {"generate": "object_id"}})],
        [status("cancel", 404)],
    ),
    "create-airport-says-200": Fault(
        "status",
        "createAirport",
        "Tạo sân bay thành công trả 201",
        [airport(role="action")],
        [status("airport", 201)],
    ),
    "unknown-flight-empty-200": Fault(
        "status",
        "getFlight",
        "Đọc chuyến bay không tồn tại trả 404",
        [step("f", "getFlight", path={"id": {"generate": "object_id"}})],
        [status("f", 404)],
    ),
    "flight-without-classes": Fault(
        "structure",
        "getFlight",
        "Chuyến bay có thông tin hạng ghế",
        [step("f", "getFlight", **FLIGHT)],
        [
            {"kind": "exists", "step": "f", "pointer": "/flightClass/economy/price"},
            status("f", 200),
        ],
    ),
    "revenue-as-text": Fault(
        "structure",
        "getStatistics",
        "Tổng doanh thu là một số",
        [step("s", "getStatistics")],
        [compare(res("s", "/totalRevenue"), "eq", lit(16160000)), status("s", 200)],
    ),
    "user-bookings-as-count": Fault(
        "structure",
        "getUser",
        "Danh sách booking của user là một mảng",
        [step("u", "getUser", path={"id": fx("user.id")})],
        [{"kind": "exists", "step": "u", "pointer": "/bookings/0"}, status("u", 200)],
    ),
    "duplicate-airport-code": Fault(
        "validation",
        "createAirport",
        "Mã sân bay là duy nhất",
        [
            airport("first"),
            step(
                "again",
                "createAirport",
                body={"code": out("first", "/airport/code"), "name": "B", "city": "B"},
            ),
        ],
        [status("first", 201), status("again", 400)],
    ),
    "passenger-any-email": Fault(
        "validation",
        "createPassenger",
        "Email hành khách phải hợp lệ",
        [step("p", "createPassenger", body={"name": "Ref", "email": "not-an-email"})],
        [status("p", 400)],
    ),
    "rename-to-taken-username": Fault(
        "validation",
        "updateUser",
        "Tên đăng nhập là duy nhất",
        [
            user("user"),
            user("other"),
            step("put", "updateUser", **USER, body={"username": out("other", "/user/username")}),
        ],
        [status("put", 400)],
    ),
    "login-any-password": Fault(
        "validation",
        "loginUser",
        "Sai mật khẩu thì không đăng nhập được",
        [
            user(),
            step(
                "login",
                "loginUser",
                body={
                    "username": out("user", "/user/username"),
                    "password": {"generate": "password"},
                },
            ),
        ],
        [status("login", 401)],
    ),
    "statistics-count-off": Fault(
        "computation",
        "getStatistics",
        "Tổng số user bằng số user trong danh sách",
        [step("all", "listUsers", "setup"), step("s", "getStatistics")],
        [compare(res("s", "/totalUsers"), "eq", {"len": res("all", "")})],
    ),
    "search-ignores-seats": Fault(
        "computation",
        "searchFlights",
        "Chỉ trả chuyến còn đủ ghế",
        cities(2),
        [
            {
                "kind": kind,
                "step": name,
                "list": "",
                "item": "/_id",
                "right": res("flight", "/flight/_id"),
            }
            for kind, name in (("contains", "few"), ("not_contains", "many"))
        ],
    ),
    "class-change-single-price": Fault(
        "computation",
        "updateBooking",
        "Đổi hạng ghế thì tính tiền cho mọi khách",
        [
            step("f", "getFlight", "setup", **FLIGHT),
            book(),
            step("put", "updateBooking", **BOOKING, body={"flightClass": "business"}),
        ],
        [
            compare(
                res("put", "/booking/totalPrice"),
                "eq",
                {"mul": [lit(2), res("f", "/flightClass/business/price")]},
            )
        ],
    ),
    "delete-user-noop": Fault(
        "state",
        "deleteUser",
        "User đã xóa thì không đọc được nữa",
        [user(), step("drop", "deleteUser", **USER), step("after", "getUser", "observe", **USER)],
        [status("drop", 200), status("after", 404)],
    ),
    "flight-status-lost": Fault(
        "state",
        "updateFlight",
        "Trạng thái chuyến bay đã sửa phải được lưu",
        [
            step("put", "updateFlight", **FLIGHT, body={"flightStatus": "Delayed"}),
            step("after", "getFlight", "observe", **FLIGHT),
        ],
        [status("put", 200), compare(res("after", "/flightStatus"), "eq", lit("Delayed"))],
    ),
    "move-keeps-old-seats": Fault(
        "state",
        "updateBooking",
        "Đổi chuyến thì chuyến cũ được hoàn ghế",
        [
            step("before", "getFlight", "setup", **FLIGHT),
            book(),
            step("put", "updateBooking", **BOOKING, body={"flightID": fx("flight2.id")}),
            step("after", "getFlight", "observe", **FLIGHT),
        ],
        [status("put", 200), compare(res("after", ECONOMY), "eq", res("before", ECONOMY))],
    ),
    "cancel-keeps-user-link": Fault(
        "state",
        "deleteBooking",
        "Booking đã hủy không còn trong danh sách của user",
        [
            book(),
            step("cancel", "deleteBooking", **BOOKING),
            step("u", "getUser", "observe", path={"id": fx("user.id")}),
        ],
        [
            status("cancel", 200),
            {
                "kind": "not_contains",
                "step": "u",
                "list": "/bookings",
                "item": "",
                "right": res("book", "/booking/_id"),
            },
        ],
    ),
    "content-change-lost": Fault(
        "state",
        "updateContent",
        "Nội dung đã sửa phải được lưu",
        [
            step(
                "new",
                "createContent",
                "setup",
                body={
                    "title": NEW,
                    "description": "Ref",
                    "image": "ref.png",
                    "contentType": "News",
                },
            ),
            step("all", "listContent", "setup"),
            step(
                "put",
                "updateContent",
                path={"id": out("all", "/0/_id")},
                body={"title": "Changed"},
            ),
            step("after", "getContent", "observe", path={"id": out("all", "/0/_id")}),
        ],
        [status("put", 200), compare(res("after", "/title"), "eq", lit("Changed"))],
    ),
    "login-returns-hash": Fault(
        "exposure",
        "loginUser",
        "Đăng nhập không trả mật khẩu",
        [
            user(),
            step(
                "login",
                "loginUser",
                body={
                    "username": out("user", "/user/username"),
                    "password": {"request": ["user", "/body/password"]},
                },
            ),
        ],
        [status("login", 200), {"kind": "absent", "step": "login", "pointer": "/user/password"}],
    ),
    "user-bookings-of-everyone": Fault(
        "exposure",
        "listUserBookings",
        "Chỉ trả booking của đúng user",
        [step("mine", "listUserBookings", path={"userID": fx("user.id")})],
        [
            {
                "kind": "forall",
                "step": "mine",
                "list": "",
                "item": "/userID",
                "op": "eq",
                "right": fx("user.id"),
            }
        ],
    ),
    "passenger-list-shows-bookings": Fault(
        "exposure",
        "listPassengers",
        "Danh sách hành khách không kèm booking",
        [step("all", "listPassengers")],
        [{"kind": "absent", "step": "all", "pointer": "/0/bookings"}, status("all", 200)],
    ),
}
FIRST_BATCH = list(FAULTS)[:12]


def manifest():
    return {
        name: {"category": f.category, "operation": f.operation, "violates": f.violates}
        for name, f in FAULTS.items()
    }


if __name__ == "__main__":
    print(json.dumps(manifest(), ensure_ascii=False, indent=1))
