
let currentStudent = null;
let qrScanner = null;

function showPage(pageId) {
    document.querySelectorAll(".page").forEach(page => {
        page.classList.add("hidden");
    });
    document.getElementById(pageId).classList.remove("hidden");
}

function escapeHTML(value) {
    return String(value).replace(/[&<>"']/g, char => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#39;"
    })[char]);
}

async function loadOptions() {
    try {
        const [departmentsResponse, eventsResponse] = await Promise.all([
            fetch("/api/departments"),
            fetch("/api/events")
        ]);

        const departments = await departmentsResponse.json();
        const events = await eventsResponse.json();

        const departmentSelect = document.getElementById("department");
        const eventSelect = document.getElementById("userEvent");
        const coordinatorEvent = document.getElementById("coordinatorEvent");

        departments.forEach(department => {
            departmentSelect.add(new Option(department, department));
        });

        events.forEach(event => {
            const label = `${event.name} - ₹${event.fee}`;
            eventSelect.add(new Option(label, event.id));
            coordinatorEvent.add(new Option(label, event.id));
        });
    } catch (error) {
        alert("Could not load departments and events. Restart the server.");
    }
}

async function coordinatorLogin() {
    const password = document.getElementById("coordinatorPassword").value;
    const errorBox = document.getElementById("loginError");

    const response = await fetch("/api/coordinator-login", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({password})
    });

    const data = await response.json();

    if (!response.ok) {
        errorBox.textContent = data.error;
        return;
    }

    errorBox.textContent = "";
    document.getElementById("coordinatorPassword").value = "";
    showPage("coordinatorDashboard");
    await loadDashboard();
}

async function coordinatorLogout() {
    await fetch("/api/coordinator-logout", {method: "POST"});
    showPage("welcome");
}

async function loadDashboard() {
    const eventId = document.getElementById("coordinatorEvent").value;
    if (!eventId) return;

    const response = await fetch(`/api/dashboard?event_id=${eventId}`);

    if (response.status === 401) {
        showPage("coordinatorLogin");
        return;
    }

    const data = await response.json();

    document.getElementById("totalStudents").textContent = data.total;
    document.getElementById("paidStudents").textContent = data.paid;
    document.getElementById("unpaidStudents").textContent = data.unpaid;
    document.getElementById("paidPercentage").textContent =
        data.percentage + "%";

    document.getElementById("collectionAmount").textContent =
        "₹" + Number(data.collected).toFixed(2);

    document.getElementById("eventDetails").textContent =
        `${data.event.name}: ₹${data.event.fee} per student. ` +
        `${data.paid} paid out of ${data.total} students.`;

    const table = document.getElementById("studentTable");
    table.innerHTML = "";

    data.students.forEach(student => {
        const status = student.paid
            ? '<span class="paid">PAID</span>'
            : '<span class="unpaid">UNPAID</span>';

        const reminder = student.paid
            ? "-"
            : `<button class="small-btn"
                onclick="sendReminder(${student.id}, '${escapeHTML(student.name)}')">
                Send message
               </button>`;

        table.innerHTML += `
            <tr>
                <td>${escapeHTML(student.name)}</td>
                <td>${escapeHTML(student.roll)}</td>
                <td>${escapeHTML(student.department)}</td>
                <td>${status}</td>
                <td>
                    <a class="qr-link" target="_blank"
                       href="/qr/${encodeURIComponent(student.roll)}">
                       View QR
                    </a>
                </td>
                <td>${reminder}</td>
            </tr>
        `;
    });
}

async function sendReminder(studentId, studentName) {
    const message = prompt(
        `Enter a payment reminder for ${studentName}:`,
        `Dear ${studentName}, please pay your college event fund.`
    );

    if (!message || !message.trim()) return;

    const response = await fetch("/api/reminder", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({
            student_id: studentId,
            message: message.trim()
        })
    });

    const data = await response.json();
    alert(data.message || data.error);

    if (response.ok) loadDashboard();
}

async function startScanner() {
    if (!document.getElementById("department").value) {
        alert("Please select your department first.");
        return;
    }

    if (!document.getElementById("userEvent").value) {
        alert("Please select an event first.");
        return;
    }

    if (typeof Html5QrcodeScanner === "undefined") {
        alert("QR scanner library could not load. Check your internet.");
        return;
    }

    if (qrScanner) {
        try {
            await qrScanner.clear();
        } catch (error) {}
    }

    qrScanner = new Html5QrcodeScanner(
        "reader",
        {fps: 10, qrbox: {width: 220, height: 220}},
        false
    );

    qrScanner.render(async decodedText => {
        document.getElementById("rollNumber").value =
            decodedText.trim().toUpperCase();

        await qrScanner.clear();
        qrScanner = null;

        findStudent();
    }, () => {});
}

async function findStudent() {
    const roll = document.getElementById("rollNumber").value.trim();
    const department = document.getElementById("department").value;
    const eventId = document.getElementById("userEvent").value;

    if (!department || !eventId || !roll) {
        alert("Select department, event and enter or scan your roll number.");
        return;
    }

    const response = await fetch(
        `/api/student?roll=${encodeURIComponent(roll)}` +
        `&department=${encodeURIComponent(department)}` +
        `&event_id=${encodeURIComponent(eventId)}`
    );

    const data = await response.json();

    if (!response.ok) {
        alert(data.error);
        document.getElementById("studentDetails").classList.add("hidden");
        currentStudent = null;
        return;
    }

    currentStudent = data;

    document.getElementById("studentDetails").classList.remove("hidden");
    document.getElementById("studentName").textContent = data.name;
    document.getElementById("studentRoll").textContent = data.roll;
    document.getElementById("studentDepartment").textContent = data.department;
    document.getElementById("studentEvent").textContent = data.event;
    document.getElementById("studentFee").textContent = data.fee;

    const status = document.getElementById("studentStatus");
    const payButton = document.getElementById("payButton");

    if (data.paid) {
        status.textContent = "✓ ALREADY PAID";
        status.className = "paid";
        payButton.classList.add("hidden");
    } else {
        status.textContent = "✗ PAYMENT PENDING";
        status.className = "unpaid";
        payButton.classList.remove("hidden");
    }

    document.getElementById("paymentMessage").textContent = "";
}

async function makePayment() {
    if (!currentStudent || currentStudent.paid) return;

    const confirmed = confirm(
        `Confirm demo payment of ₹${currentStudent.fee} for ${currentStudent.event}?`
    );

    if (!confirmed) return;

    const response = await fetch("/api/pay", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({
            student_id: currentStudent.id,
            event_id: document.getElementById("userEvent").value
        })
    });

    const data = await response.json();

    if (!response.ok) {
        alert(data.error);
        return;
    }

    document.getElementById("paymentMessage").textContent = data.message;
    await findStudent();
}

document.addEventListener("DOMContentLoaded", loadOptions);
