
// ========================================
// 1. API CONFIGURATION
// ========================================

// Capacitor Android uses https://localhost as its WebView origin.
// Keep the deployed website on its own origin and route Android to Render.
const IS_NATIVE_APP =
    window.Capacitor?.isNativePlatform?.() === true ||
    window.location.hostname === "localhost";

const API_URL = IS_NATIVE_APP
    ? "https://ai-document-assistant-rag-660a.onrender.com"
    : window.location.origin;

function isAdminUser() {
    return document.getElementById("accountRole")?.textContent.trim().toLowerCase() === "admin";
}

// Store documents returned by the backend.
let allDocuments = [];


// ========================================
// 2. INITIALIZE FRONTEND
// ========================================

document.addEventListener("DOMContentLoaded", () => {
    const authYear = document.getElementById("authYear");

    if (authYear) {
        authYear.textContent = new Date().getFullYear();
    }

    initializeTheme();
    initializeAuthentication();
});


// ========================================
// THEME: LIGHT / DARK MODE
// ========================================

function initializeTheme() {
    let savedTheme = "light";

    try {
        savedTheme = localStorage.getItem("kiranai-theme") || "light";
    } catch (_) {
        // Continue with the default theme if browser storage is unavailable.
    }

    applyTheme(savedTheme);

    // One delegated listener supports the login screen and workspace.
    document.addEventListener("click", (event) => {
        const button = event.target.closest("[data-theme-toggle]");

        if (!button) return;

        const currentTheme =
            document.documentElement.dataset.theme || "light";

        const nextTheme =
            currentTheme === "dark" ? "light" : "dark";

        applyTheme(nextTheme);

        try {
            localStorage.setItem("kiranai-theme", nextTheme);
        } catch (_) {
            // Theme still applies for the current page session.
        }
    });
}


// ========================================
// APPLY THEME
// ========================================

function applyTheme(theme) {
    const selectedTheme = theme === "dark" ? "dark" : "light";

    document.documentElement.dataset.theme = selectedTheme;

    document.querySelectorAll("[data-theme-toggle]").forEach((button) => {
        const isDark = selectedTheme === "dark";

        button.setAttribute(
            "aria-label",
            isDark ? "Switch to light mode" : "Switch to dark mode"
        );

        button.setAttribute("aria-pressed", String(isDark));

        const icon = button.querySelector(".theme-toggle-icon");
        const label = button.querySelector(".theme-toggle-label");

        if (icon) {
            icon.textContent = isDark ? "\u2600\uFE0F" : "\u{1F319}";
        }

        if (label) {
            label.textContent = isDark ? "Light mode" : "Dark mode";
        }
    });
}


// ========================================
// AUTHENTICATION INITIALIZATION
// ========================================

async function initializeAuthentication() {
    document.getElementById("showLoginTab")
        .addEventListener("click", () => showAuthForm("login"));

    document.getElementById("showRegisterTab")
        .addEventListener("click", () => showAuthForm("register"));

    document.getElementById("loginForm")
        .addEventListener("submit", handleLogin);

    document.getElementById("registerForm")
        .addEventListener("submit", handleRegister);

    document.getElementById("verifyEmailForm")
        .addEventListener("submit", handleEmailVerification);

    document.getElementById("resendVerificationBtn")
        .addEventListener("click", handleResendVerification);

    document.getElementById("logoutBtn")
        .addEventListener("click", handleLogout);

    try {
        const response = await fetch(`${API_URL}/auth/me`, {
            credentials: "include"
        });

        if (!response.ok) {
            throw new Error("No active session");
        }

        const result = await response.json();

        enterWorkspace(result.user);

    } catch (_) {
        showAuthentication();
    }
}


// ========================================
// SHOW LOGIN / REGISTER FORM
// ========================================

function showAuthForm(mode) {
    const login = mode === "login";
    const loginForm = document.getElementById("loginForm");
    const registerForm = document.getElementById("registerForm");
    const verifyForm = document.getElementById("verifyEmailForm");

    loginForm.hidden = !login;
    registerForm.hidden = login;
    verifyForm.hidden = true;

    document.getElementById("showLoginTab")
        .classList.toggle("active", login);

    document.getElementById("showRegisterTab")
        .classList.toggle("active", !login);

    document.getElementById("loginMessage").textContent = "";
    document.getElementById("registerMessage").textContent = "";
}

function showVerificationForm(email) {
    document.getElementById("loginForm").hidden = true;
    document.getElementById("registerForm").hidden = true;
    document.getElementById("verifyEmailForm").hidden = false;

    document.getElementById("verifyEmail").value = email;
    document.getElementById("verificationCode").value = "";
    document.getElementById("verificationMessage").textContent = "";

    document.getElementById("showLoginTab").classList.remove("active");
    document.getElementById("showRegisterTab").classList.remove("active");
}


// ========================================
// SHOW AUTHENTICATION SCREEN
// ========================================

function showAuthentication() {
    document.getElementById("authScreen").hidden = false;
    document.getElementById("appLayout").hidden = true;

    showAuthForm("login");
}


// ========================================
// ENTER WORKSPACE
// ========================================

function enterWorkspace(user) {
    document.getElementById("authScreen").hidden = true;
    document.getElementById("appLayout").hidden = false;

    document.getElementById("accountEmail").textContent = user.email;
    document.getElementById("accountRole").textContent = user.role;

    document.getElementById("accountAvatar").textContent =
        (user.email || "K").charAt(0).toUpperCase();

    // Normalize role to avoid case-sensitive admin checks.
    const userRole = (user.role || "").trim().toLowerCase();
    const isAdmin = userRole === "admin";

    // Admin-only monitoring navigation.
    const adminLink = document.getElementById("adminMonitoringNav");

    if (adminLink) {
        adminLink.hidden = !isAdmin;
    }
    // Admin Dashboard navigation visibility.
    const adminDashboardLink = document.getElementById("adminDashboardNav");

    if (adminDashboardLink) {
        adminDashboardLink.hidden = !isAdmin;
    }

    // Admin-only database monitoring section.
    const monitoringSection = document.getElementById("monitoring");

    if (monitoringSection) {
        monitoringSection.hidden = !isAdmin;
    }

    // Initialize workspace features.
    initializeDocumentFilters();
    initializeMobileNavigation();
    initializeCentralAssistant();

    // Open Dashboard first for each authenticated session.
    if (window.location.hash !== "#dashboard") {
        window.location.hash = "dashboard";
    }

    loadDocuments();
    loadDashboardSummary();
    initializeWorkspaceNavigation(isAdmin);

    // Only admins load database monitoring.
    if (isAdmin) {
        loadAdminDashboardSummary();
        loadDatabaseMonitoring();
    }
}


// ========================================
// LOGIN
// ========================================

async function handleLogin(event) {
    event.preventDefault();

    const button = document.getElementById("loginSubmit");
    const message = document.getElementById("loginMessage");

    button.disabled = true;

    message.className = "auth-message";
    message.textContent = "Signing in...";

    try {
        const response = await fetch(`${API_URL}/auth/login`, {
            method: "POST",
            credentials: "include",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                email: document.getElementById("loginEmail").value.trim(),
                password: document.getElementById("loginPassword").value
            })
        });

        const result = await response.json();

        if (!response.ok) {
            throw new Error(result.detail || "Unable to sign in.");
        }

        enterWorkspace(result.user);

    } catch (error) {
        message.textContent = error.message;

    } finally {
        button.disabled = false;
    }
}


// ========================================
// REGISTER
// ========================================

async function handleRegister(event) {
    event.preventDefault();

    const button = document.getElementById("registerSubmit");
    const message = document.getElementById("registerMessage");

    const password =
        document.getElementById("registerPassword").value;

    if (password.length < 12) {
        message.textContent =
            "Password must contain at least 12 characters.";

        return;
    }

    button.disabled = true;

    message.className = "auth-message";
    message.textContent = "Creating your account...";

    try {
        const response = await fetch(`${API_URL}/auth/register`, {
            method: "POST",
            credentials: "include",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                full_name: document.getElementById("registerFullName").value.trim(),
                email: document.getElementById("registerEmail").value.trim(),
                password: password
            })
        });

        const result = await response.json();

        if (!response.ok) {
            const detail = result.detail;
        const errorMessage = Array.isArray(detail)
            ? detail.map(item => item.msg).join(", ")
            : typeof detail === "string"
                ? detail
                : "Registration failed.";

        throw new Error(errorMessage);
        }

        message.className = "auth-message success";

        message.textContent =
            "Account created successfully! Please check your email for the 6-digit verification code.";

        const registeredEmail =
            document.getElementById("registerEmail").value.trim();

        document.getElementById("registerPassword").value = "";

        showVerificationForm(registeredEmail);

    } catch (error) {
        message.textContent = error.message;

    } finally {
        button.disabled = false;
    }
}


// ========================================

// ========================================
// EMAIL OTP VERIFICATION
// ========================================

async function handleEmailVerification(event) {
    event.preventDefault();

    const button = document.getElementById("verifyEmailSubmit");
    const message = document.getElementById("verificationMessage");
    const email = document.getElementById("verifyEmail").value.trim();
    const code = document.getElementById("verificationCode").value.trim();

    button.disabled = true;
    message.textContent = "Verifying your email...";

    try {
        const response = await fetch(`${API_URL}/auth/verify-email`, {
            method: "POST",
            credentials: "include",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ email, code })
        });

        const result = await response.json();

        if (!response.ok) {
            const detail = result.detail;
            const error = typeof detail === "string"
                ? detail
                : "Email verification failed.";
            throw new Error(error);
        }

        message.className = "auth-message success";
        message.textContent = result.message || "Email verified successfully.";

        document.getElementById("loginEmail").value = email;
        document.getElementById("loginPassword").value = "";
        document.getElementById("verificationCode").value = "";

        setTimeout(() => showAuthForm("login"), 1500);

    } catch (error) {
        message.className = "auth-message";
        message.textContent = error.message;
    } finally {
        button.disabled = false;
    }
}


// ========================================
// RESEND EMAIL VERIFICATION CODE
// ========================================

async function handleResendVerification() {
    const button = document.getElementById("resendVerificationBtn");
    const message = document.getElementById("verificationMessage");
    const email = document.getElementById("verifyEmail").value.trim();

    if (!email) {
        message.textContent = "Please enter your email address.";
        return;
    }

    button.disabled = true;
    message.textContent = "Requesting a new verification code...";

    try {
        const response = await fetch(`${API_URL}/auth/resend-verification`, {
            method: "POST",
            credentials: "include",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ email })
        });

        const result = await response.json();

        if (!response.ok) {
            const detail = result.detail;
            throw new Error(
                typeof detail === "string" ? detail : "Could not resend the code."
            );
        }

        message.className = "auth-message success";
        message.textContent = result.message || "Verification code request processed.";

    } catch (error) {
        message.className = "auth-message";
        message.textContent = error.message;
    } finally {
        button.disabled = false;
    }
}

// LOGOUT
// ========================================

async function handleLogout() {
    const button = document.getElementById("logoutBtn");

    button.disabled = true;

    try {
        await fetch(`${API_URL}/auth/logout`, {
            method: "POST",
            credentials: "include"
        });

    } finally {
        button.disabled = false;

        allDocuments = [];

        showAuthentication();
    }
}




// ========================================
// 3. DOCUMENT SEARCH AND FILTER
// ========================================

function initializeDocumentFilters() {
    const searchInput = document.getElementById("documentSearch");
    const statusFilter = document.getElementById("statusFilter");

    if (!searchInput || !statusFilter) {
        console.error("Document search/filter elements were not found.");
        return;
    }

    // Workspace can be entered again after logout/login.
    if (searchInput.dataset.listenersInitialized === "true") {
        return;
    }

    searchInput.addEventListener("input", renderDocuments);
    statusFilter.addEventListener("change", renderDocuments);

    searchInput.dataset.listenersInitialized = "true";
}


function renderDocuments() {

    const tableBody = document.getElementById("documentTableBody");

    const searchInput = document.getElementById("documentSearch");

    const statusFilter = document.getElementById("statusFilter");

    const resultCount = document.getElementById("documentResultCount");


    const searchTerm = searchInput.value.trim().toLowerCase();

    const selectedStatus = statusFilter.value;


    const filteredDocuments = allDocuments.filter(doc => {

        const filenameMatches = (doc.filename || "")
            .toLowerCase()
            .includes(searchTerm);

        const statusMatches =
            selectedStatus === "all" ||
            doc.status === selectedStatus;

        return filenameMatches && statusMatches;

    });


    resultCount.textContent =
        `Showing ${filteredDocuments.length} of ${allDocuments.length} documents`;


    tableBody.replaceChildren();


    if (filteredDocuments.length === 0) {

        const row = document.createElement("tr");

        const cell = document.createElement("td");

        cell.colSpan = 5;

        cell.className = "empty-message";

        cell.textContent = allDocuments.length === 0
            ? "No documents uploaded yet."
            : "No documents match your search or filter.";

        row.appendChild(cell);

        tableBody.appendChild(row);

        return;

    }


    filteredDocuments.forEach(doc => {

        const row = document.createElement("tr");


        // Filename
        const filenameCell = document.createElement("td");

        filenameCell.textContent = "\uD83D\uDCC4 " + doc.filename;


        // Status
        const statusCell = document.createElement("td");

        const statusBadge = document.createElement("span");

        const allowedStatuses = [
            "processed",
            "processing",
            "failed"
        ];

        statusBadge.className =
            "status-badge status-" +
            (allowedStatuses.includes(doc.status)
                ? doc.status
                : "other");

        statusBadge.textContent = doc.status || "Unknown";

        statusCell.appendChild(statusBadge);


        // Chunks
        const chunksCell = document.createElement("td");

        chunksCell.textContent = isAdminUser()
            ? (doc.total_chunks ?? 0)
            : "\u2014";


        // Upload date
        const dateCell = document.createElement("td");

        const uploadDate = new Date(doc.created_at);

        dateCell.textContent = Number.isNaN(uploadDate.getTime())
            ? "Not available"
            : uploadDate.toLocaleString();


        // View details
        const actionCell = document.createElement("td");

        const viewButton = document.createElement("button");

        viewButton.type = "button";

        viewButton.className = "view-btn";

        viewButton.textContent = "View Details";


        viewButton.addEventListener("click", () => {

            viewDocumentDetails(doc.document_id);

        });


        actionCell.appendChild(viewButton);


        row.append(
            filenameCell,
            statusCell,
            chunksCell,
            dateCell,
            actionCell
        );


        tableBody.appendChild(row);

    });

}


// ========================================
// 4. LOAD DOCUMENTS
// ========================================

async function loadDocuments(preferredDocumentId = null) {

    const select = document.getElementById("documentSelect");

    const tableBody = document.getElementById("documentTableBody");


    try {

        const previousSelection = preferredDocumentId || select.value;


        const response = await fetch(
            `${API_URL}/documents/list`,
            { credentials: "include" }
        );

        const result = await response.json();


        if (!response.ok) {

            throw new Error(
                result.detail || "Unable to load documents."
            );

        }


        allDocuments = result.documents || [];


        // Dashboard counts
        document.getElementById("totalDocuments").textContent =
            result.total_documents ?? allDocuments.length;


        const processedCount = allDocuments.filter(
            doc => doc.status === "processed"
        ).length;


        document.getElementById("processedDocuments").textContent =
            processedCount;


        // Render searchable document table
        renderDocuments();


        // Populate AI document dropdown
        select.replaceChildren();


        const allOption = document.createElement("option");

        allOption.value = "all";

        allOption.textContent = "All Documents";

        select.appendChild(allOption);


        allDocuments
            .filter(doc => doc.status === "processed")
            .forEach(doc => {

                const option = document.createElement("option");

                option.value = doc.document_id;

                option.textContent = isAdminUser()
                    ? `${doc.filename} (${doc.total_chunks ?? 0} chunks)`
                    : doc.filename;

                select.appendChild(option);

            });


        // Restore previous selection if available
        const selectionExists = Array.from(select.options).some(
            option => option.value === previousSelection
        );


        select.value = selectionExists
            ? previousSelection
            : "all";


    } catch (error) {

        console.error("Document loading error:", error);


        tableBody.replaceChildren();


        const row = document.createElement("tr");

        const cell = document.createElement("td");

        cell.colSpan = 5;

        cell.className = "empty-message";

        cell.textContent =
            "Unable to load documents: " + error.message;


        row.appendChild(cell);

        tableBody.appendChild(row);


        document.getElementById("documentResultCount").textContent =
            "Unable to load documents";


        select.replaceChildren();


        const option = document.createElement("option");

        option.value = "";

        option.textContent = "Unable to load documents";

        select.appendChild(option);

    }

}



// ========================================
// 5. UPLOAD PDF
// ========================================

async function uploadDocument() {

    const fileInput = document.getElementById("pdfFile");
    const uploadBtn = document.getElementById("uploadBtn");
    const status = document.getElementById("uploadStatus");
    const documentInfo = document.getElementById("documentInfo");

    const file = fileInput.files[0];

    if (!file) {
        status.textContent = "Please select a PDF file.";
        return;
    }

    if (!file.name.toLowerCase().endsWith(".pdf")) {
        status.textContent = "Only PDF files are supported.";
        return;
    }

    if (file.size > 20 * 1024 * 1024) {
        status.textContent = "PDF file must not exceed 20 MB.";
        return;
    }

    const formData = new FormData();
    formData.append("file", file);

    uploadBtn.disabled = true;
    status.textContent = "Uploading and processing PDF...";
    documentInfo.textContent = "";

    try {

        const response = await fetch(
            `${API_URL}/documents/upload`,
            {
                method: "POST",
                credentials: "include",
                body: formData
            }
        );

        const result = await response.json();

        if (!response.ok) {
            throw new Error(
                result.detail || "Upload failed."
            );
        }

        status.textContent = result.message;

        // Show detailed upload information only to admins.
        if (isAdminUser()) {

            documentInfo.textContent =
                `Filename: ${result.filename} | ` +
                `Chunks: ${result.total_chunks} | ` +
                `Status: ${result.status}`;

        } else {

            documentInfo.textContent =
                `Filename: ${result.filename} | ` +
                `Status: ${result.status}`;

        }

        await loadDocuments(result.document_id);

        // Clear document search and status filters.
        document.getElementById("documentSearch").value = "";
        document.getElementById("statusFilter").value = "all";

        renderDocuments();

        // Refresh database monitoring for admins only.
        if (isAdminUser()) {
            await loadDatabaseMonitoring();
        }

        fileInput.value = "";

    } catch (error) {

        status.textContent = "Error: " + error.message;
        console.error("Upload error:", error);

    } finally {

        uploadBtn.disabled = false;

    }

}


// ========================================
// 6. VIEW DOCUMENT DETAILS
// ========================================

async function viewDocumentDetails(documentId) {

    const detailsDiv = document.getElementById("documentDetails");

    detailsDiv.textContent = "Loading document details...";

    try {

        const response = await fetch(
            `${API_URL}/documents/details/${encodeURIComponent(documentId)}`,
            { credentials: "include" }
        );

        const result = await response.json();

        if (!response.ok) {
            throw new Error(
                result.detail || "Unable to retrieve document details."
            );
        }

        detailsDiv.replaceChildren();

        const card = document.createElement("div");
        card.className = "details-card";

        const heading = document.createElement("h3");
        heading.textContent = "Document Details";
        card.appendChild(heading);

        function addDetail(label, value) {

            const paragraph = document.createElement("p");

            const strong = document.createElement("strong");
            strong.textContent = label + ": ";

            paragraph.appendChild(strong);

            paragraph.appendChild(
                document.createTextNode(value ?? "Not available")
            );

            card.appendChild(paragraph);

        }

        // General document information.
        addDetail("Filename", result.filename);
        addDetail("Content Type", result.content_type);
        addDetail("File Size", `${result.file_size} bytes`);
        addDetail("Status", result.status);

        if (isAdminUser()) {
            addDetail("Total Chunks", result.total_chunks);
        }

        const createdDate = new Date(result.created_at);

        addDetail(
            "Uploaded Date",
            Number.isNaN(createdDate.getTime())
                ? "Not available"
                : createdDate.toLocaleString()
        );

        // Display RAG chunk details only to admins.
        if (isAdminUser()) {

            const chunkHeading = document.createElement("h3");
            chunkHeading.textContent = "Document Text Chunks";

            card.appendChild(chunkHeading);

            if (!result.chunks || result.chunks.length === 0) {

                const message = document.createElement("p");
                message.textContent = "No chunks found.";

                card.appendChild(message);

            } else {

                result.chunks.forEach(chunk => {

                    const chunkBox = document.createElement("div");
                    chunkBox.className = "chunk-item";

                    const chunkTitle = document.createElement("h4");

                    chunkTitle.textContent =
                        `Chunk ${chunk.chunk_index}`;

                    const chunkContent = document.createElement("p");

                    chunkContent.textContent =
                        chunk.content_preview || "No preview available.";

                    chunkBox.append(chunkTitle, chunkContent);

                    card.appendChild(chunkBox);

                });

            }

        }

        detailsDiv.appendChild(card);

        detailsDiv.scrollIntoView({
            behavior: "smooth",
            block: "start"
        });

    } catch (error) {

        detailsDiv.textContent =
            "Error loading document details: " + error.message;

        console.error("Document details error:", error);

    }

}


// ========================================
// 7. ASK AI QUESTION
// ========================================

async function askQuestion() {

    const questionInput = document.getElementById("question");
    const documentSelect = document.getElementById("documentSelect");
    const askBtn = document.getElementById("askBtn");
    const loading = document.getElementById("loading");
    const answerSection = document.getElementById("answerSection");
    const answerDiv = document.getElementById("answer");
    const sourcesDiv = document.getElementById("sources");

    const question = questionInput.value.trim();
    const selectedDocument = documentSelect.value;

    if (!selectedDocument) {
        alert("Please select a document or All Documents.");
        return;
    }

    if (!question) {
        alert("Please enter your question.");
        return;
    }

    const documentId =
        selectedDocument === "all" ? null : selectedDocument;

    askBtn.disabled = true;

    loading.textContent = documentId === null
        ? "Searching all documents and generating answer..."
        : "Searching selected document and generating answer...";

    answerSection.style.display = "none";
    answerDiv.textContent = "";
    sourcesDiv.replaceChildren();

    try {

        const response = await fetch(
            `${API_URL}/documents/ask`,
            {
                method: "POST",
                credentials: "include",

                headers: {
                    "Content-Type": "application/json"
                },

                body: JSON.stringify({
                    question: question,
                    top_k: 3,
                    document_id: documentId
                })

            }
        );

        const result = await response.json();

        if (!response.ok) {
            throw new Error(
                result.detail || "Question processing failed."
            );
        }

        answerDiv.textContent =
            result.answer || "No answer was returned.";

        // Display retrieved sources.
        const sources = result.sources || [];

        const adminUser = isAdminUser();

        sources.forEach((source, index) => {

            const item = document.createElement("div");
            item.className = "source-item";

            const sourceTitle = document.createElement("strong");

            // Admin sees source ID; normal users see Source number.
            sourceTitle.textContent = adminUser
                ? (source.source_id || `S${index + 1}`)
                : `Source ${index + 1}`;

            const metadata = document.createElement("p");

            if (adminUser) {

                // Detailed RAG metadata for admins.
                metadata.textContent =
                    `File: ${source.filename || "Unknown"} | ` +
                    `Chunk: ${source.chunk_index ?? "N/A"} | ` +
                    `Similarity: ${source.similarity ?? "N/A"}`;

                item.append(sourceTitle, metadata);

                // Content preview visible only to admins.
                if (source.content_preview) {

                    const preview = document.createElement("p");

                    preview.className = "source-preview";
                    preview.textContent = source.content_preview;

                    item.appendChild(preview);

                }

            } else {

                // Simple source information for normal users.
                metadata.textContent =
                    `File: ${source.filename || "Document"}`;

                item.append(sourceTitle, metadata);

            }

            sourcesDiv.appendChild(item);

        });

        if (sources.length === 0) {
            sourcesDiv.textContent = "No matching sources found.";
        }

        answerSection.style.display = "block";
        loading.textContent = "";

        answerSection.scrollIntoView({
            behavior: "smooth",
            block: "start"
        });

    } catch (error) {

        loading.textContent = "Error: " + error.message;
        console.error("Ask question error:", error);

    } finally {

        askBtn.disabled = false;

    }

}


// ========================================
// 8. MOBILE SIDEBAR NAVIGATION
// ========================================

function initializeMobileNavigation() {
    const sidebar = document.getElementById("sidebar");
    const overlay = document.getElementById("sidebarOverlay");
    const menuToggle = document.getElementById("menuToggle");

    if (!sidebar || !overlay || !menuToggle) {
        console.error("Mobile navigation elements were not found.");
        return;
    }

    // Prevent duplicate click, resize and keyboard handlers.
    if (menuToggle.dataset.listenersInitialized === "true") {
        return;
    }

    const navLinks = document.querySelectorAll(
        ".sidebar-nav .nav-item"
    );


    function openMenu() {

        sidebar.classList.add("mobile-open");

        overlay.classList.add("visible");

        menuToggle.setAttribute("aria-expanded", "true");

        document.body.classList.add("menu-open");

    }


    function closeMenu() {

        sidebar.classList.remove("mobile-open");

        overlay.classList.remove("visible");

        menuToggle.setAttribute("aria-expanded", "false");

        document.body.classList.remove("menu-open");

    }


    menuToggle.addEventListener("click", () => {

        const isOpen = sidebar.classList.contains("mobile-open");


        if (isOpen) {

            closeMenu();

        } else {

            openMenu();

        }

    });


    overlay.addEventListener("click", closeMenu);


    navLinks.forEach(link => {

        link.addEventListener("click", () => {

            navLinks.forEach(item =>
                item.classList.remove("active")
            );

            link.classList.add("active");

            closeMenu();

        });

    });


    // Close mobile sidebar when returning to desktop width
    window.addEventListener("resize", () => {

        if (window.innerWidth > 760) {

            closeMenu();

        }

    });

    menuToggle.dataset.listenersInitialized = "true";

    // Close sidebar using Escape key
    document.addEventListener("keydown", event => {

        if (event.key === "Escape") {

            closeMenu();

        }

    });

}


// ========================================
// 9. POSTGRESQL DATABASE MONITORING
// ========================================

async function loadDatabaseMonitoring() {

    const refreshBtn = document.getElementById(
        "refreshMonitoringBtn"
    );

    const statusMessage = document.getElementById(
        "monitoringStatus"
    );

    const updatedAt = document.getElementById(
        "monitoringUpdatedAt"
    );


    if (refreshBtn) {

        refreshBtn.disabled = true;

        refreshBtn.textContent = "Loading...";

    }


    if (statusMessage) {

        statusMessage.textContent =
            "Loading PostgreSQL monitoring information...";

    }


    try {

        const response = await fetch(
            `${API_URL}/monitoring/database`,
            { credentials: "include" }
        );


        const result = await response.json();


        if (!response.ok) {

            throw new Error(
                result.detail ||
                "Unable to load database monitoring."
            );

        }


        if (result.status !== "connected") {

            throw new Error(
                result.error || "Database is disconnected."
            );

        }


        // ------------------------------------
        // DATABASE OVERVIEW
        // ------------------------------------

        document.getElementById("dbStatus").textContent =
            "Connected";


        document.getElementById("dbName").textContent =
            result.database.name;


        document.getElementById("dbSize").textContent =
            result.database.size;


        // ------------------------------------
        // DOCUMENT STATISTICS
        // ------------------------------------

        document.getElementById("monitorDocuments").textContent =
            result.documents.total;


        document.getElementById(
            "monitorProcessedDocuments"
        ).textContent =
            `Processed: ${result.documents.processed}`;


        document.getElementById("monitorChunks").textContent =
            result.chunks.total;


        document.getElementById("monitorEmbeddings").textContent =
            `Embeddings: ${result.chunks.embeddings}`;


        // ------------------------------------
        // DATABASE HEALTH
        // ------------------------------------

        const version = result.database.version || "Not available";


        document.getElementById("dbVersion").textContent =
            version.split(" on ")[0];


        document.getElementById("activeConnections").textContent =
            result.connections.active;


        document.getElementById("totalConnections").textContent =
            `Total: ${result.connections.total} / ${result.connections.maximum}`;


        document.getElementById("missingEmbeddings").textContent =
            result.chunks.missing_embeddings;


        document.getElementById("monitoringQueryTime").textContent =
            `${result.monitoring_query_time_seconds} s`;


        // ------------------------------------
        // STORAGE INFORMATION
        // ------------------------------------

        document.getElementById("documentsTableSize").textContent =
            result.storage.documents_table;


        document.getElementById("chunksTableSize").textContent =
            result.storage.chunks_table;


        // ------------------------------------
        // MONITORING STATUS
        // ------------------------------------

        statusMessage.textContent =
            "Database monitoring information loaded successfully.";


        updatedAt.textContent =
            `Last updated: ${new Date().toLocaleString()}`;


    } catch (error) {

        console.error("Database monitoring error:", error);


        document.getElementById("dbStatus").textContent =
            "Disconnected";


        statusMessage.textContent =
            "Monitoring error: " + error.message;


    } finally {

        if (refreshBtn) {

            refreshBtn.disabled = false;

            refreshBtn.textContent = "\u21BB Refresh Monitoring";

        }

    }

}


// ========================================
// CENTRAL AI ASSISTANT
// ========================================

let activeAssistantConversationId = null;
let assistantIsSending = false;
let assistantHasInitialized = false;
let assistantSpeechRecognition = null;
let assistantIsListening = false;
let assistantSpeakNextResponse = false;
let assistantVoiceDraft = false;
let assistantCurrentUtterance = null;
let assistantSpeechGeneration = 0;
let assistantSpeechAbortController = null;
let assistantSpeechAudio = null;
let assistantSpeechObjectUrl = null;
let assistantLastSpeechText = "";
let assistantLastSpeechLanguage = "en-IN";
let assistantLastSpeechMode = null;

function initializeCentralAssistant() {
    const form = document.getElementById("assistantChatForm");
    if (!form) return;

    if (!form.dataset.listenersInitialized) {
        form.addEventListener("submit", sendAssistantMessage);
        const input = document.getElementById("assistantChatInput");
        input?.addEventListener("keydown", event => {
            if (event.key === "Enter" && !event.shiftKey) {
                event.preventDefault();
                form.requestSubmit();
            }
        });
        document.getElementById("newAssistantChat")?.addEventListener("click", startNewAssistantConversation);
        document.getElementById("refreshAssistantHistory")?.addEventListener("click", loadAssistantConversations);
        document.getElementById("assistantMicButton")?.addEventListener("click", toggleAssistantVoiceInput);
        document.getElementById("assistantStopSpeakingButton")?.addEventListener("click", stopAssistantSpeech);
        document.getElementById("assistantPlaySpeechButton")?.addEventListener("click", playAssistantSpeech);
        window.addEventListener("pagehide", cleanupAssistantVoice);
        document.addEventListener("visibilitychange", () => {
            if (document.hidden) cleanupAssistantVoice();
        });
        form.dataset.listenersInitialized = "true";
    }

    if (!assistantHasInitialized) {
        assistantHasInitialized = true;
        loadAssistantConversations();
    }
}

function setAssistantStatus(message, isError = false) {
    const status = document.getElementById("assistantChatStatus");
    if (!status) return;
    status.textContent = message || "";
    status.classList.toggle("is-error", Boolean(isError));
}

function setAssistantSending(sending) {
    assistantIsSending = sending;
    const button = document.getElementById("assistantSendButton");
    const input = document.getElementById("assistantChatInput");
    if (button) {
        button.disabled = sending;
        button.textContent = sending ? "Sending…" : "Send";
    }
    if (input) input.disabled = sending;
}

function renderAssistantEmptyState() {
    const messages = document.getElementById("assistantChatMessages");
    if (!messages) return;
    messages.replaceChildren();
    const wrapper = document.createElement("div");
    wrapper.className = "central-empty-state";
    const icon = document.createElement("div");
    icon.className = "central-empty-icon";
    icon.textContent = "\u2726";
    const heading = document.createElement("h3");
    heading.textContent = "What would you like help with?";
    const description = document.createElement("p");
    description.textContent = "Ask a question or tell me what you are working on.";
    wrapper.append(icon, heading, description);
    messages.appendChild(wrapper);
}


// Render a safe, deliberately limited Markdown subset.
// All text is inserted with textContent; raw HTML from model output is never executed.
function appendSafeInlineMarkdown(parent, source) {
    const pattern = /(\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)|`([^`]+)`|\*\*([^*]+)\*\*|__([^_]+)__|\*([^*]+)\*|_([^_]+)_)/g;
    let lastIndex = 0;
    let match;

    while ((match = pattern.exec(source)) !== null) {
        if (match.index > lastIndex) {
            parent.appendChild(document.createTextNode(source.slice(lastIndex, match.index)));
        }

        if (match[2] && match[3]) {
            const link = document.createElement("a");
            link.textContent = match[2];
            link.href = match[3];
            link.target = "_blank";
            link.rel = "noopener noreferrer";
            parent.appendChild(link);
        } else if (match[4]) {
            const code = document.createElement("code");
            code.textContent = match[4];
            parent.appendChild(code);
        } else {
            const strongText = match[5] || match[6];
            const italicText = match[7] || match[8];
            if (strongText !== undefined) {
                const strong = document.createElement("strong");
                strong.textContent = strongText;
                parent.appendChild(strong);
            } else if (italicText !== undefined) {
                const italic = document.createElement("em");
                italic.textContent = italicText;
                parent.appendChild(italic);
            }
        }
        lastIndex = pattern.lastIndex;
    }

    if (lastIndex < source.length) {
        parent.appendChild(document.createTextNode(source.slice(lastIndex)));
    }
}

function renderAssistantMarkdown(container, markdown) {
    container.replaceChildren();
    const lines = String(markdown ?? "").replace(/\r\n?/g, "\n").split("\n");
    let index = 0;

    const isTableDivider = line =>
        /^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?\s*$/.test(line);

    const splitTableRow = line =>
        line.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map(cell => cell.trim());

    while (index < lines.length) {
        const line = lines[index];
        const trimmed = line.trim();

        if (!trimmed) {
            index++;
            continue;
        }

        if (trimmed.startsWith("```")) {
            const language = trimmed.slice(3).trim();
            const codeLines = [];
            index++;
            while (index < lines.length && !lines[index].trim().startsWith("```")) {
                codeLines.push(lines[index]);
                index++;
            }
            if (index < lines.length) index++;
            const pre = document.createElement("pre");
            const code = document.createElement("code");
            if (/^[a-z0-9+#.-]{1,24}$/i.test(language)) code.dataset.language = language;
            code.textContent = codeLines.join("\n");
            pre.appendChild(code);
            container.appendChild(pre);
            continue;
        }

        if (/^#{1,6}\s+/.test(trimmed)) {
            const match = trimmed.match(/^(#{1,6})\s+(.*)$/);
            const heading = document.createElement(`h${Math.min(match[1].length, 4)}`);
            appendSafeInlineMarkdown(heading, match[2]);
            container.appendChild(heading);
            index++;
            continue;
        }

        if (index + 1 < lines.length && trimmed.includes("|") && isTableDivider(lines[index + 1])) {
            const headers = splitTableRow(trimmed);
            const table = document.createElement("table");
            table.className = "central-markdown-table";
            const thead = document.createElement("thead");
            const headerRow = document.createElement("tr");
            headers.forEach(value => {
                const th = document.createElement("th");
                appendSafeInlineMarkdown(th, value);
                headerRow.appendChild(th);
            });
            thead.appendChild(headerRow);
            table.appendChild(thead);
            index += 2;

            const tbody = document.createElement("tbody");
            while (index < lines.length && lines[index].trim() && lines[index].includes("|")) {
                const cells = splitTableRow(lines[index]);
                const row = document.createElement("tr");
                headers.forEach((_, cellIndex) => {
                    const td = document.createElement("td");
                    appendSafeInlineMarkdown(td, cells[cellIndex] || "");
                    row.appendChild(td);
                });
                tbody.appendChild(row);
                index++;
            }
            table.appendChild(tbody);
            container.appendChild(table);
            continue;
        }

        if (/^[-*]\s+/.test(trimmed) || /^\d+[.)]\s+/.test(trimmed)) {
            const ordered = /^\d+[.)]\s+/.test(trimmed);
            const list = document.createElement(ordered ? "ol" : "ul");
            while (index < lines.length) {
                const itemLine = lines[index].trim();
                const itemMatch = ordered
                    ? itemLine.match(/^\d+[.)]\s+(.*)$/)
                    : itemLine.match(/^[-*]\s+(.*)$/);
                if (!itemMatch) break;
                const li = document.createElement("li");
                appendSafeInlineMarkdown(li, itemMatch[1]);
                list.appendChild(li);
                index++;
            }
            container.appendChild(list);
            continue;
        }

        if (trimmed.startsWith(">")) {
            const quote = document.createElement("blockquote");
            while (index < lines.length && lines[index].trim().startsWith(">")) {
                const paragraph = document.createElement("p");
                appendSafeInlineMarkdown(paragraph, lines[index].trim().replace(/^>\s?/, ""));
                quote.appendChild(paragraph);
                index++;
            }
            container.appendChild(quote);
            continue;
        }

        if (/^([-*_])\1\1+\s*$/.test(trimmed)) {
            container.appendChild(document.createElement("hr"));
            index++;
            continue;
        }

        const paragraphLines = [];
        while (index < lines.length && lines[index].trim()) {
            const current = lines[index].trim();
            if (paragraphLines.length && (
                /^```/.test(current) ||
                /^#{1,6}\s+/.test(current) ||
                /^[-*]\s+/.test(current) ||
                /^\d+[.)]\s+/.test(current) ||
                current.startsWith(">")
            )) break;
            paragraphLines.push(current);
            index++;
        }
        const paragraph = document.createElement("p");
        appendSafeInlineMarkdown(paragraph, paragraphLines.join(" "));
        container.appendChild(paragraph);
    }
}

function installAssistantMarkdownStyles() {
    if (document.getElementById("centralAssistantMarkdownStyles")) return;
    const style = document.createElement("style");
    style.id = "centralAssistantMarkdownStyles";
    style.textContent = `
        .central-message-content { line-height: 1.65; overflow-wrap: anywhere; }
        .central-message-content > :first-child { margin-top: 0; }
        .central-message-content > :last-child { margin-bottom: 0; }
        .central-message-content h1, .central-message-content h2,
        .central-message-content h3, .central-message-content h4 {
            line-height: 1.3; margin: 1em 0 .45em; color: inherit;
        }
        .central-message-content h1 { font-size: 1.35em; }
        .central-message-content h2 { font-size: 1.2em; }
        .central-message-content h3, .central-message-content h4 { font-size: 1.08em; }
        .central-message-content p { margin: .55em 0; white-space: pre-wrap; }
        .central-message-content ul, .central-message-content ol {
            margin: .55em 0; padding-left: 1.5rem;
        }
        .central-message-content li { margin: .25em 0; }
        .central-message-content pre {
            overflow-x: auto; padding: .85rem 1rem; margin: .75rem 0;
            border-radius: 9px; background: rgba(0,0,0,.22);
            border: 1px solid rgba(140,150,180,.25);
        }
        .central-message-content pre code { white-space: pre; font-family: Consolas, monospace; }
        .central-message-content :not(pre) > code {
            padding: .12em .35em; border-radius: 4px;
            background: rgba(120,130,160,.2); font-family: Consolas, monospace;
        }
        .central-message-content blockquote {
            margin: .7em 0; padding: .15em .8em;
            border-left: 3px solid #6485df; opacity: .9;
        }
        .central-message-content a { text-decoration: underline; }
        .central-markdown-table { width: 100%; border-collapse: collapse; margin: .75em 0; }
        .central-markdown-table th, .central-markdown-table td {
            padding: .5rem .65rem; text-align: left; vertical-align: top;
            border: 1px solid rgba(140,150,180,.3);
        }
        .central-markdown-table th { font-weight: 700; background: rgba(120,130,160,.12); }
        .central-message-content hr { border: 0; border-top: 1px solid rgba(140,150,180,.3); margin: .8em 0; }
    `;
    document.head.appendChild(style);
}

function appendAssistantMessage(role, content, sources = []) {
    const messages = document.getElementById("assistantChatMessages");
    if (!messages) return;

    messages.querySelector(".central-empty-state")?.remove();

    const item = document.createElement("article");
    item.className = `central-message ${role === "user" ? "from-user" : "from-assistant"}`;

    const label = document.createElement("div");
    label.className = "central-message-label";
    label.textContent = role === "user" ? "You" : "AI Assistant";

    const body = document.createElement("div");
    body.className = "central-message-content";

    if (role === "assistant") {
        installAssistantMarkdownStyles();
        renderAssistantMarkdown(body, content);

        if (Array.isArray(sources) && sources.length > 0) {
            const sourceSection = document.createElement("section");
            sourceSection.className = "assistant-sources";

            const heading = document.createElement("h4");
            heading.textContent = "Sources";
            sourceSection.appendChild(heading);

            sources.forEach((source, index) => {
                const url = source.url || source.uri;
                if (typeof url !== "string" ||
                    !/^https?:\/\//i.test(url)) {
                    return;
                }

                const sourceItem = document.createElement("div");
                sourceItem.className = "assistant-source-item";

                const link = document.createElement("a");
                link.href = url;
                link.target = "_blank";
                link.rel = "noopener noreferrer";
                link.textContent =
                    source.title || source.name || `Source ${index + 1}`;

                sourceItem.appendChild(link);

                if (source.published_date || source.date) {
                    const date = document.createElement("span");
                    date.className = "assistant-source-date";
                    date.textContent =
                        source.published_date || source.date;
                    sourceItem.appendChild(date);
                }

                sourceSection.appendChild(sourceItem);
            });

            if (sourceSection.children.length > 1) {
                body.appendChild(sourceSection);
            }
        }
    } else {
        body.textContent = String(content ?? "");
    }

    item.append(label, body);
    messages.appendChild(item);
    messages.scrollTop = messages.scrollHeight;
}

async function assistantApiRequest(path, options = {}) {
    const response = await fetch(`${API_URL}${path}`, {
        ...options,
        credentials: "include",
        headers: {
            ...(options.body ? { "Content-Type": "application/json" } : {}),
            ...(options.headers || {})
        }
    });
    let data = {};
    try { data = await response.json(); } catch (_) { /* response may be empty */ }
    if (!response.ok) {
        const detail = typeof data.detail === "string" ? data.detail : "The request could not be completed.";
        throw new Error(detail);
    }
    return data;
}

async function loadAssistantConversations() {
    const list = document.getElementById("assistantConversationList");
    if (!list) return;
    list.textContent = "Loading conversations\u2026";
    try {
        const data = await assistantApiRequest("/api/v1/assistant/conversations");
        const conversations = Array.isArray(data) ? data : (data.conversations || data.items || []);
        list.replaceChildren();
        if (!conversations.length) {
            const empty = document.createElement("p");
            empty.className = "central-muted";
            empty.textContent = "No conversations yet. Start a new chat.";
            list.appendChild(empty);
            return;
        }
        conversations.forEach(conversation => {
            const row = document.createElement("div");
            row.className = "central-conversation-row";
            const open = document.createElement("button");
            open.type = "button";
            open.className = "central-conversation-open";
            open.textContent = conversation.title || "New conversation";
            open.title = open.textContent;
            open.classList.toggle("is-current", conversation.id === activeAssistantConversationId);
            open.addEventListener("click", () => loadAssistantConversation(conversation.id));
            const remove = document.createElement("button");
            remove.type = "button";
            remove.className = "central-conversation-delete";
            remove.textContent = "\u00D7";
            remove.title = "Delete conversation";
            remove.setAttribute("aria-label", `Delete ${open.textContent}`);
            remove.addEventListener("click", () => deleteAssistantConversation(conversation.id));
            row.append(open, remove);
            list.appendChild(row);
        });
    } catch (error) {
        list.textContent = error.message || "Could not load conversation history.";
        setAssistantStatus("Conversation history could not be loaded. Please check your connection and sign-in.", true);
    }
}

async function loadAssistantConversation(conversationId) {
    if (!conversationId || assistantIsSending) return;
    cleanupAssistantVoice();
    assistantVoiceDraft = false;
    setAssistantStatus("Loading conversation\u2026");
    try {
        const data = await assistantApiRequest(`/api/v1/assistant/conversations/${encodeURIComponent(conversationId)}`);
        const messages = Array.isArray(data) ? data : (data.messages || []);
        activeAssistantConversationId = conversationId;
        const panel = document.getElementById("assistantChatMessages");
        panel?.replaceChildren();
        if (!messages.length) renderAssistantEmptyState();
        messages.forEach(message =>
    appendAssistantMessage(
        message.role,
        message.content,
        message.metadata?.sources || []
    )
);
        await loadAssistantConversations();
    } catch (error) {
        setAssistantStatus(error.message || "Could not open this conversation.", true);
    }
}

function startNewAssistantConversation() {
    if (assistantIsSending) return;
    cleanupAssistantVoice();
    assistantVoiceDraft = false;
    activeAssistantConversationId = null;
    renderAssistantEmptyState();
    setAssistantStatus("");
    const input = document.getElementById("assistantChatInput");
    if (input) { input.value = ""; input.focus(); }
    loadAssistantConversations();
}

async function deleteAssistantConversation(conversationId) {
    if (!conversationId || assistantIsSending) return;
    if (!window.confirm("Delete this conversation? This cannot be undone.")) return;
    try {
        await assistantApiRequest(`/api/v1/assistant/conversations/${encodeURIComponent(conversationId)}`, { method: "DELETE" });
        if (activeAssistantConversationId === conversationId) startNewAssistantConversation();
        await loadAssistantConversations();
        setAssistantStatus("Conversation deleted.");
    } catch (error) {
        setAssistantStatus(error.message || "Could not delete this conversation.", true);
    }
}

async function sendAssistantMessage(event) {
    event.preventDefault();
    if (assistantIsSending) return;
    const input = document.getElementById("assistantChatInput");
    const message = input?.value.trim();
    if (!message) return;
    assistantSpeakNextResponse = assistantVoiceDraft;
    assistantVoiceDraft = false;

    setAssistantSending(true);
    setAssistantStatus("AI Assistant is preparing a response\u2026");
    appendAssistantMessage("user", message);
    input.value = "";
    try {
        const payload = { message, mode: "general" };
        if (activeAssistantConversationId) payload.conversation_id = activeAssistantConversationId;
        const data = await assistantApiRequest("/api/v1/assistant/chat", {
            method: "POST",
            body: JSON.stringify(payload)
        });
        if (!data.success || !data.answer) throw new Error("The assistant did not return a valid response.");
        activeAssistantConversationId = data.conversation_id || activeAssistantConversationId;
        appendAssistantMessage("assistant", data.answer, data.sources || []);
        if (assistantSpeakNextResponse) speakAssistantResponse(data.answer);
        setAssistantStatus("");
        await loadAssistantConversations();
    } catch (error) {
        appendAssistantMessage("assistant", "I couldn't complete that request. Please try again.");
        setAssistantStatus(error.message || "Message failed. Please try again.", true);
    } finally {
        assistantSpeakNextResponse = false;
        setAssistantSending(false);
        input?.focus();
    }
}

// ========================================
// BROWSER VOICE INPUT AND OUTPUT
// ========================================

function setAssistantVoiceStatus(message, isError = false) {
    const status = document.getElementById("assistantVoiceStatus");
    if (!status) return;
    status.textContent = message;
    status.classList.toggle("is-error", Boolean(isError));
}

function getAssistantSpeechLanguage() {
    return document.getElementById("assistantVoiceLanguage")?.value || "en-IN";
}

function getAssistantRecognitionConstructor() {
    return window.SpeechRecognition || window.webkitSpeechRecognition || null;
}

function toggleAssistantVoiceInput() {
    if (assistantIsListening) {
        if (isNativeCapacitorApp()) {
            stopNativeAssistantVoiceInput();
        } else {
            assistantSpeechRecognition?.stop();
        }
        return;
    }

    if (isNativeCapacitorApp()) {
        startNativeAssistantVoiceInput();
    } else {
        startAssistantVoiceInput();
    }
}

function isNativeCapacitorApp() {
    return Boolean(window.Capacitor?.isNativePlatform?.());
}

let assistantNativeRecognitionHandles = [];
let assistantNativeRecognitionBaseText = "";
let assistantNativeRecognitionLastText = "";

function setAssistantMicButtonState(listening) {
    const button = document.getElementById("assistantMicButton");
    if (!button) return;
    button.textContent = listening ? "\u25A0 Stop listening" : "\uD83C\uDF99 Start speaking";
    button.setAttribute("aria-pressed", listening ? "true" : "false");
}

function updateAssistantVoiceTranscript(transcript) {
    const input = document.getElementById("assistantChatInput");
    const spoken = String(transcript || "").trim();
    if (!input || !spoken) return;

    const base = assistantNativeRecognitionBaseText;
    input.value = `${base}${base ? " " : ""}${spoken}`.slice(0, 4000);
    assistantNativeRecognitionLastText = spoken;
    assistantVoiceDraft = true;
    setAssistantVoiceStatus(`Hearing: ${spoken}`);
}

async function finishNativeAssistantVoiceInput(message = "") {
    assistantIsListening = false;
    setAssistantMicButtonState(false);

    const handles = assistantNativeRecognitionHandles.splice(0);
    await Promise.all(handles.map(async handle => {
        try { await handle.remove(); } catch (_) { /* listener already removed */ }
    }));

    if (message) {
        setAssistantVoiceStatus(message);
    } else if (assistantNativeRecognitionLastText.trim()) {
        setAssistantVoiceStatus("Transcript ready. Review or edit it, then press Send.");
    } else if (!document.getElementById("assistantVoiceStatus")?.classList.contains("is-error")) {
        setAssistantVoiceStatus("Listening stopped.");
    }
}

async function stopNativeAssistantVoiceInput() {
    const plugin = window.KiranSpeechRecognition;
    if (!plugin) {
        await finishNativeAssistantVoiceInput("Native speech recognition is unavailable. Please update the app.");
        return;
    }

    try {
        await plugin.stop();
    } catch (_) {
        // The recognizer may already have stopped; still reset the UI below.
    }
    if (assistantIsListening) {
        await finishNativeAssistantVoiceInput("Listening stopped.");
    }
}

async function startNativeAssistantVoiceInput() {
    const plugin = window.KiranSpeechRecognition;

    if (!plugin || typeof plugin.start !== "function") {
        setAssistantVoiceStatus("Android speech recognition is not installed in this app build. Rebuild and reinstall the updated APK.", true);
        return;
    }
    if (assistantIsSending) {
        setAssistantVoiceStatus("Please wait for the current assistant response to finish.", true);
        return;
    }

    stopAssistantSpeech();
    assistantNativeRecognitionBaseText = document.getElementById("assistantChatInput")?.value.trim() || "";
    assistantNativeRecognitionLastText = "";

    try {
        const availability = await plugin.available();
        if (!availability?.available) {
            setAssistantVoiceStatus("Speech recognition is unavailable on this device. Check that a speech recognition service is enabled.", true);
            return;
        }

        let permission = await plugin.checkPermissions();
        if (permission?.speechRecognition !== "granted") {
            permission = await plugin.requestPermissions();
        }
        if (permission?.speechRecognition !== "granted") {
            setAssistantVoiceStatus("Microphone permission was not granted. Allow microphone access in Android app settings.", true);
            return;
        }

        const language = getAssistantSpeechLanguage();

        const partialHandle = await plugin.addListener("partialResults", data => {
            const match = Array.isArray(data?.matches) ? data.matches[0] : "";
            if (match) updateAssistantVoiceTranscript(match);
        });
        assistantNativeRecognitionHandles.push(partialHandle);

        const stateHandle = await plugin.addListener("listeningState", data => {
            if (data?.status === "started") {
                assistantIsListening = true;
                setAssistantMicButtonState(true);
                setAssistantVoiceStatus(`Listening in ${language}. Speak now…`);
            } else if (data?.status === "stopped") {
                finishNativeAssistantVoiceInput();
            }
        });
        assistantNativeRecognitionHandles.push(stateHandle);

        assistantIsListening = true;
        setAssistantMicButtonState(true);
        setAssistantVoiceStatus(`Starting microphone for ${language}…`);

        await plugin.start({
            language,
            maxResults: 1,
            partialResults: true,
            popup: false
        });
    } catch (error) {
        await finishNativeAssistantVoiceInput();
        const detail = String(error?.message || error || "");
        if (/denied|permission/i.test(detail)) {
            setAssistantVoiceStatus("Microphone permission was denied. Allow microphone access in Android app settings.", true);
        } else {
            setAssistantVoiceStatus("Could not start Android speech recognition. Check the device speech service and try again.", true);
        }
    }
}

function startAssistantVoiceInput() {
    const Recognition = getAssistantRecognitionConstructor();
    if (!Recognition) {
        setAssistantVoiceStatus("Speech recognition is not supported in this browser. Try a supported browser such as Chrome or Edge.", true);
        return;
    }
    if (!window.isSecureContext && location.hostname !== "localhost" && location.hostname !== "127.0.0.1") {
        setAssistantVoiceStatus("Microphone access requires HTTPS or localhost.", true);
        return;
    }
    if (assistantIsSending) {
        setAssistantVoiceStatus("Please wait for the current assistant response to finish.", true);
        return;
    }

    stopAssistantSpeech();
    const recognition = new Recognition();
    assistantSpeechRecognition = recognition;
    recognition.lang = getAssistantSpeechLanguage();
    recognition.continuous = false;
    recognition.interimResults = true;
    recognition.maxAlternatives = 1;

    const input = document.getElementById("assistantChatInput");
    const originalText = input?.value.trim() || "";
    let finalTranscript = "";

    recognition.onstart = () => {
        assistantIsListening = true;
        setAssistantMicButtonState(true);
        setAssistantVoiceStatus(`Listening in ${recognition.lang}. Speak now…`);
    };

    recognition.onresult = event => {
        let interimTranscript = "";
        for (let index = event.resultIndex; index < event.results.length; index += 1) {
            const transcript = event.results[index][0]?.transcript || "";
            if (event.results[index].isFinal) finalTranscript += `${transcript} `;
            else interimTranscript += transcript;
        }
        if (input) {
            const recognizedText = `${originalText}${originalText && (finalTranscript || interimTranscript) ? " " : ""}${finalTranscript}${interimTranscript}`.trim();
            input.value = recognizedText.slice(0, 4000);
            if (finalTranscript.trim()) assistantVoiceDraft = true;
        }
        setAssistantVoiceStatus(interimTranscript ? `Hearing: ${interimTranscript}` : "Transcript captured. You can edit it before sending.");
    };

    recognition.onerror = event => {
        const messages = {
            "not-allowed": "Microphone permission was denied. Allow microphone access in your browser settings.",
            "service-not-allowed": "The browser speech service is unavailable.",
            "no-speech": "No speech was detected. Please try again.",
            "audio-capture": "No microphone was found or it is unavailable."
        };
        setAssistantVoiceStatus(messages[event.error] || `Speech recognition error: ${event.error}.`, true);
    };

    recognition.onend = () => {
        assistantIsListening = false;
        assistantSpeechRecognition = null;
        setAssistantMicButtonState(false);
        if (finalTranscript.trim()) setAssistantVoiceStatus("Transcript ready. Review or edit it, then press Send.");
        else if (!document.getElementById("assistantVoiceStatus")?.classList.contains("is-error")) setAssistantVoiceStatus("Listening stopped.");
    };

    try {
        recognition.start();
    } catch (_) {
        assistantSpeechRecognition = null;
        assistantIsListening = false;
        setAssistantMicButtonState(false);
        setAssistantVoiceStatus("Could not start microphone input. Please try again.", true);
    }
}

function cleanTextForSpeech(value) {
    return String(value || "")
        .replace(/```[\s\S]*?```/g, " ")
        .replace(/`([^`]+)`/g, "$1")
        .replace(/!\[([^\]]*)\]\([^)]+\)/g, "$1")
        .replace(/\[([^\]]+)\]\([^)]+\)/g, "$1")
        .replace(/^\s{0,3}#{1,6}\s*/gm, "")
        .replace(/^\s*>\s?/gm, "")
        .replace(/^\s*[-*+]\s+/gm, "")
        .replace(/^\s*(\d+)[.)]\s+/gm, (_, digits) => {
            const number = Number(digits);
            const ordinals = {
                1: "First, ",
                2: "Second, ",
                3: "Third, ",
                4: "Fourth, ",
                5: "Fifth, "
            };
            return ordinals[number] || `${number}, `;
        })
        .replace(/[*_~]/g, "")
        .replace(/[ \t]+/g, " ")
        .replace(/\s*\n+\s*/g, ". ")
        .replace(/(?:\.\s*){2,}/g, ". ")
        .trim();
}

function getBrowserVoice(language) {
    if (!window.speechSynthesis) return null;
    const voices = window.speechSynthesis.getVoices() || [];
    const normalized = String(language || "en-IN").toLowerCase();
    const baseLanguage = normalized.split("-")[0];
    return voices.find(voice => String(voice.lang).toLowerCase() === normalized)
        || voices.find(voice => String(voice.lang).toLowerCase().startsWith(`${baseLanguage}-`))
        || null;
}

function setSpeechButtons({ speaking = false, playable = false } = {}) {
    const stopButton = document.getElementById("assistantStopSpeakingButton");
    const playButton = document.getElementById("assistantPlaySpeechButton");
    if (stopButton) stopButton.disabled = !speaking;
    if (playButton) playButton.disabled = !playable || speaking;
}

function speakWithBrowserVoice(text, language, generation) {
    const cleanedText = cleanTextForSpeech(text);
    const status = document.getElementById("assistantVoiceStatus");

    if (!cleanedText) {
        setAssistantVoiceStatus("There is no text available to speak.", true);
        setSpeechButtons({ playable: false });
        return false;
    }

    if (!window.speechSynthesis || typeof SpeechSynthesisUtterance === "undefined") {
        setAssistantVoiceStatus("Browser speech playback is not supported in this browser.", true);
        setSpeechButtons({ playable: false });
        return false;
    }

    // Voice lists may load asynchronously in Chrome. Refresh once before deciding.
    const voice = getBrowserVoice(language);
    if (!voice) {
        const message = language === "kn-IN"
            ? "Kannada browser voice is not installed. Google Cloud Kannada TTS needs permission, or use a Kannada-compatible TTS provider."
            : `No ${language} browser voice is available. Install or enable a compatible voice, then reload the page.`;
        if (status) status.textContent = message;
        status?.classList.add("is-error");
        setSpeechButtons({ playable: false });
        assistantLastSpeechMode = null;
        return false;
    }

    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(cleanedText);

    utterance.voice = voice;
    utterance.lang = language;
    utterance.rate = 0.95;
    utterance.pitch = 1;
    assistantCurrentUtterance = utterance;
    assistantLastSpeechMode = "browser";

    utterance.onstart = () => {
        if (generation !== assistantSpeechGeneration) return;
        setSpeechButtons({ speaking: true, playable: true });
        setAssistantVoiceStatus(`Speaking with browser voice (${voice.name}, ${voice.lang})\u2026`);
    };
    utterance.onend = () => {
        if (generation !== assistantSpeechGeneration) return;
        assistantCurrentUtterance = null;
        setSpeechButtons({ playable: true });
        setAssistantVoiceStatus("Response playback finished.");
    };
    utterance.onerror = event => {
        if (generation !== assistantSpeechGeneration) return;
        assistantCurrentUtterance = null;
        setSpeechButtons({ playable: true });
        setAssistantVoiceStatus(`Browser speech playback failed${event?.error ? ` (${event.error})` : ""}.`, true);
    };

    try {
        window.speechSynthesis.speak(utterance);
        // Some browsers queue speech without firing onstart immediately.
        setSpeechButtons({ speaking: true, playable: true });
        return true;
    } catch (error) {
        assistantCurrentUtterance = null;
        setSpeechButtons({ playable: true });
        setAssistantVoiceStatus("Could not start browser speech playback.", true);
        return false;
    }
}

async function speakWithNativeVoice(text, language, generation) {
    const plugin = window.KiranNativeTTS;
    if (!isNativeCapacitorApp() || !plugin || typeof plugin.speak !== "function") return false;

    const cleanedText = cleanTextForSpeech(text);
    if (!cleanedText) return false;

    try {
        setAssistantVoiceStatus(`Preparing Android voice (${language})…`);
        const [languageResult, voiceResult] = await Promise.all([
            plugin.getSupportedLanguages(),
            plugin.getSupportedVoices().catch(() => ({ voices: [] }))
        ]);
        if (generation !== assistantSpeechGeneration) return true;

        const languages = Array.isArray(languageResult?.languages) ? languageResult.languages : [];
        const normalized = String(language || "en-IN").toLowerCase();
        const baseLanguage = normalized.split("-")[0];
        const nativeLanguage = languages.find(item => String(item).toLowerCase() === normalized)
            || languages.find(item => String(item).toLowerCase().startsWith(`${baseLanguage}-`));

        if (!nativeLanguage) {
            setAssistantVoiceStatus(`This device does not currently have an Android voice installed for ${language}. Trying cloud speech…`, true);
            return false;
        }

        const voices = Array.isArray(voiceResult?.voices) ? voiceResult.voices : [];
        const matchingVoiceIndexes = voices
            .map((voice, index) => ({ voice, index }))
            .filter(item => {
                const voiceLanguage = String(item.voice?.lang || "").toLowerCase();
                return voiceLanguage === String(nativeLanguage).toLowerCase()
                    || voiceLanguage.startsWith(`${baseLanguage}-`);
            });

        // Prefer a voice explicitly labelled female only when the engine exposes that information.
        const explicitlyFemale = matchingVoiceIndexes.find(item =>
            /\b(female|woman)\b/i.test(`${item.voice?.name || ""} ${item.voice?.voiceURI || ""}`)
        );
        const selectedVoice = explicitlyFemale || matchingVoiceIndexes[0];

        const options = {
            text: cleanedText,
            lang: nativeLanguage,
            rate: 0.95,
            pitch: 1.0,
            volume: 1.0
        };
        if (selectedVoice) options.voice = selectedVoice.index;

        assistantLastSpeechMode = "native";
        setSpeechButtons({ speaking: true, playable: true });
        setAssistantVoiceStatus(`Speaking with Android voice (${nativeLanguage})…`);

        await plugin.speak(options);

        if (generation === assistantSpeechGeneration) {
            setSpeechButtons({ speaking: false, playable: true });
            setAssistantVoiceStatus("Response playback finished.");
        }
        return true;
    } catch (error) {
        if (generation !== assistantSpeechGeneration) return true;
        assistantLastSpeechMode = null;
        setSpeechButtons({ speaking: false, playable: true });
        setAssistantVoiceStatus("Android voice playback is unavailable. Trying cloud speech…");
        return false;
    }
}

async function speakAssistantResponse(text) {
    stopAssistantSpeech(false);
    const generation = assistantSpeechGeneration;
    const language = getAssistantSpeechLanguage();
    const originalText = String(text || "").slice(0, 4000);
    assistantLastSpeechText = originalText;
    assistantLastSpeechLanguage = language;
    assistantLastSpeechMode = null;

    if (!originalText.trim()) {
        setAssistantVoiceStatus("There is no assistant response to speak.", true);
        return;
    }

    setSpeechButtons({ speaking: false, playable: true });

    if (isNativeCapacitorApp()) {
        const nativeStarted = await speakWithNativeVoice(originalText, language, generation);
        if (nativeStarted || generation !== assistantSpeechGeneration) return;
    }

    setAssistantVoiceStatus("Trying cloud speech; browser voice will be used if available\\u2026");

    const controller = new AbortController();
    assistantSpeechAbortController = controller;
    let cloudSpeechError = "";

    try {
        const response = await fetch(`${API_URL}/api/v1/assistant/speech`, {
            method: "POST",
            credentials: "include",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ text: originalText, language }),
            signal: controller.signal
        });

        if (generation !== assistantSpeechGeneration) return;
        if (!response.ok) {
            // Preserve a safe server message for the final status while trying browser fallback.
            try {
                const errorBody = await response.json();
                cloudSpeechError = typeof errorBody.detail === "string"
                    ? errorBody.detail
                    : `Speech service returned HTTP ${response.status}.`;
            } catch (_) {
                cloudSpeechError = `Speech service returned HTTP ${response.status}.`;
            }
            throw new Error(cloudSpeechError);
        }

        const audioBlob = await response.blob();
        if (generation !== assistantSpeechGeneration) return;
        if (!audioBlob.size) throw new Error("Cloud TTS returned empty audio.");

        if (assistantSpeechObjectUrl) URL.revokeObjectURL(assistantSpeechObjectUrl);
        assistantSpeechObjectUrl = URL.createObjectURL(audioBlob);
        assistantSpeechAudio = new Audio(assistantSpeechObjectUrl);
        assistantSpeechAudio.preload = "auto";
        assistantLastSpeechMode = "cloud";

        assistantSpeechAudio.onended = () => {
            if (generation !== assistantSpeechGeneration) return;
            // Keep the audio element available for replay.
            setSpeechButtons({ speaking: false, playable: true });
            setAssistantVoiceStatus("Response playback finished.");
        };
        assistantSpeechAudio.onerror = () => {
            if (generation !== assistantSpeechGeneration) return;
            assistantSpeechAudio = null;
            setAssistantVoiceStatus("Cloud audio playback failed. Trying browser voice\u2026");
            speakWithBrowserVoice(originalText, language, generation);
        };

        try {
            await assistantSpeechAudio.play();
            if (generation === assistantSpeechGeneration) {
                setSpeechButtons({ speaking: true, playable: true });
                setAssistantVoiceStatus(`Speaking (${language})\u2026`);
            }
            return;
        } catch (playError) {
            if (generation !== assistantSpeechGeneration) return;
            setAssistantVoiceStatus("Cloud audio could not start. Trying browser voice\u2026");
        }
    } catch (error) {
        if (error.name === "AbortError" || generation !== assistantSpeechGeneration) return;
        // Do not expose the Google Cloud permission error as the final UI status.
    } finally {
        if (generation === assistantSpeechGeneration) assistantSpeechAbortController = null;
    }

    if (generation === assistantSpeechGeneration) {
        const started = speakWithBrowserVoice(originalText, language, generation);
        if (!started && language === "kn-IN" && cloudSpeechError) {
            setAssistantVoiceStatus(cloudSpeechError, true);
        } else if (!started && language !== "kn-IN") {
            setAssistantVoiceStatus(`Cloud speech is unavailable and no ${language} browser voice was found.`, true);
        }
    }
}

async function playAssistantSpeech() {
    if (!assistantLastSpeechText) {
        setAssistantVoiceStatus("There is no response to replay yet.", true);
        return;
    }

    const generation = assistantSpeechGeneration;
    const stopButton = document.getElementById("assistantStopSpeakingButton");
    const playButton = document.getElementById("assistantPlaySpeechButton");

    if (assistantLastSpeechMode === "native" && isNativeCapacitorApp()) {
        const nativeStarted = await speakWithNativeVoice(
            assistantLastSpeechText,
            assistantLastSpeechLanguage,
            generation
        );
        if (nativeStarted) return;
        await speakAssistantResponse(assistantLastSpeechText);
        return;
    }

    if (assistantLastSpeechMode === "cloud" && assistantSpeechAudio) {
        try {
            assistantSpeechAudio.currentTime = 0;
            await assistantSpeechAudio.play();
            setSpeechButtons({ speaking: true, playable: true });
            setAssistantVoiceStatus("Playing spoken response\u2026");
            return;
        } catch (_) {
            // Fall through to browser voice.
        }
    }

    const started = speakWithBrowserVoice(assistantLastSpeechText, assistantLastSpeechLanguage, generation);
    if (!started) {
        if (stopButton) stopButton.disabled = true;
        if (playButton) playButton.disabled = false;
    }
}

function stopAssistantSpeech(announce = true) {
    // Invalidate pending network/audio callbacks before stopping playback.
    assistantSpeechGeneration += 1;

    if (assistantSpeechAbortController) {
        assistantSpeechAbortController.abort();
        assistantSpeechAbortController = null;
    }

    // Pause and rewind, but retain cloud audio for the Play button.
    if (assistantSpeechAudio) {
        assistantSpeechAudio.pause();
        try {
            assistantSpeechAudio.currentTime = 0;
        } catch (_) {
            // Audio may not have loaded metadata yet.
        }
    }

    if (window.speechSynthesis) {
        window.speechSynthesis.cancel();
    }

    if (isNativeCapacitorApp() && window.KiranNativeTTS?.stop) {
        window.KiranNativeTTS.stop().catch(() => {});
    }

    assistantCurrentUtterance = null;
    setSpeechButtons({ playable: Boolean(assistantLastSpeechText) });

    if (announce) {
        setAssistantVoiceStatus("Audio stopped.");
    }
}

function cleanupAssistantVoice() {
    if (assistantSpeechRecognition) {
        try { assistantSpeechRecognition.abort(); } catch (_) { /* already stopped */ }
    }
    assistantSpeechRecognition = null;
    if (isNativeCapacitorApp() && window.KiranSpeechRecognition?.stop) {
        window.KiranSpeechRecognition.stop().catch(() => {});
        finishNativeAssistantVoiceInput();
    }
    assistantIsListening = false;
    stopAssistantSpeech();
    setAssistantMicButtonState(false);
}

// ========================================
// 10. EXPOSE HTML BUTTON FUNCTIONS
// ========================================

window.uploadDocument = uploadDocument;

window.loadDocuments = loadDocuments;

window.askQuestion = askQuestion;

window.viewDocumentDetails = viewDocumentDetails;

window.loadDatabaseMonitoring = loadDatabaseMonitoring;


// ========================================
// KIRANAI DASHBOARD - LIVE SUMMARY
// ========================================

function formatDashboardStorage(bytes) {
    const value = Number(bytes) || 0;

    if (value < 1024) return `${value} B`;
    if (value < 1024 * 1024) return `${(value / 1024).toFixed(1)} KB`;
    if (value < 1024 * 1024 * 1024) {
        return `${(value / (1024 * 1024)).toFixed(1)} MB`;
    }

    return `${(value / (1024 * 1024 * 1024)).toFixed(2)} GB`;
}

function formatDashboardDate(value) {
    if (!value) return "Date unavailable";

    const date = new Date(value);

    if (Number.isNaN(date.getTime())) return "Date unavailable";

    return date.toLocaleDateString(undefined, {
        day: "numeric",
        month: "short",
        year: "numeric"
    });
}

function setDashboardProgress(id, count, total) {
    const element = document.getElementById(id);
    if (!element) return;

    const percentage = total > 0
        ? Math.min(100, Math.max(0, (count / total) * 100))
        : 0;

    element.style.width = `${percentage}%`;
}

function renderDashboardEmpty(container, message) {
    if (!container) return;

    const empty = document.createElement("div");
    empty.className = "dashboard-empty-state";
    empty.textContent = message;

    container.replaceChildren(empty);
}

function renderDashboardActivity(containerId, items, type) {
    const container = document.getElementById(containerId);
    if (!container) return;

    container.replaceChildren();

    if (!Array.isArray(items) || items.length === 0) {
        renderDashboardEmpty(
            container,
            type === "document"
                ? "No documents uploaded yet."
                : "No conversations yet."
        );
        return;
    }

    items.forEach(item => {
        const row = document.createElement("div");
        row.className = "dashboard-activity-item";

        const icon = document.createElement("div");
        icon.className = "dashboard-activity-icon";
        icon.textContent = type === "document" ? "PDF" : "AI";

        const details = document.createElement("div");
        details.className = "dashboard-activity-details";

        const title = document.createElement("strong");
        title.textContent = type === "document"
            ? (item.filename || "Untitled document")
            : (item.title || "Untitled conversation");

        const date = document.createElement("small");
        date.textContent = formatDashboardDate(
            item.created_at || item.updated_at
        );

        details.append(title, date);
        row.append(icon, details);

        if (type === "document") {
            const statusText = String(item.status || "unknown").toLowerCase();
            const allowedStatuses = ["processed", "processing", "failed"];
            const statusClass = allowedStatuses.includes(statusText)
                ? statusText
                : "";

            const status = document.createElement("span");
            status.className = `dashboard-status ${statusClass}`;
            status.textContent = item.status || "Unknown";
            row.append(status);
        }

        container.append(row);
    });
}

async function loadDashboardSummary() {
    try {
        const response = await fetch(
            `${API_URL}/api/v1/dashboard/summary`,
            { credentials: "include" }
        );

        const data = await response.json();

        if (!response.ok || !data.success) {
            throw new Error(
                data.detail || "Unable to load dashboard information."
            );
        }

        const documents = data.documents || {};
        const assistant = data.assistant || {};

        const total = Number(documents.total) || 0;
        const processed = Number(documents.processed) || 0;
        const processing = Number(documents.processing) || 0;
        const failed = Number(documents.failed) || 0;

        const setText = (id, value) => {
            const element = document.getElementById(id);
            if (element) element.textContent = String(value);
        };

        setText("totalDocuments", total);
        setText("processedDocuments", processed);
        setText("dashboardConversations",
            Number(assistant.total_conversations) || 0);
        setText("dashboardStorage",
            formatDashboardStorage(documents.storage_bytes));
        setText("dashboardProcessedCount", processed);
        setText("dashboardProcessingCount", processing);
        setText("dashboardFailedCount", failed);
        setText("dashboardTotalChunks",
            Number(documents.total_chunks) || 0);

        setDashboardProgress("dashboardProcessedBar", processed, total);
        setDashboardProgress("dashboardProcessingBar", processing, total);
        setDashboardProgress("dashboardFailedBar", failed, total);

        renderDashboardActivity(
            "dashboardRecentDocuments",
            data.recent_documents,
            "document"
        );

        renderDashboardActivity(
            "dashboardRecentConversations",
            data.recent_conversations,
            "conversation"
        );

        console.info("Dashboard summary loaded successfully.");

    } catch (error) {
        console.error("Dashboard loading error:", error);

        renderDashboardEmpty(
            document.getElementById("dashboardRecentDocuments"),
            "Unable to load recent documents."
        );

        renderDashboardEmpty(
            document.getElementById("dashboardRecentConversations"),
            "Unable to load recent conversations."
        );
    }
}


// ========================================
// KIRANAI - WORKSPACE SECTION NAVIGATION
// ========================================

function initializeWorkspaceNavigation(isAdmin) {
    window.kiranAIIsAdmin = Boolean(isAdmin);

    function showWorkspaceSection() {
        const pageContent = document.querySelector(".page-content");
        if (!pageContent) return;

        let sectionId = window.location.hash.replace(/^#/, "");

        if (!sectionId || sectionId === "dashboard") {
            sectionId = "dashboard";
        }

        if ((sectionId === "monitoring" || sectionId === "adminDashboard") && !window.kiranAIIsAdmin) {
            sectionId = "dashboard";
            window.history.replaceState(null, "", "#dashboard");
        }

        const sections = pageContent.querySelectorAll(":scope > section");

        sections.forEach(section => {
            section.hidden = true;
        });

        if (sectionId === "dashboard") {
            const dashboardSections = [
                pageContent.querySelector("#dashboard"),
                pageContent.querySelector(".dashboard-stats-grid"),
                ...pageContent.querySelectorAll(".dashboard-content-grid")
            ];

            dashboardSections.forEach(section => {
                if (section) section.hidden = false;
            });
        } else {
            const selectedSection = document.getElementById(sectionId);

            if (selectedSection && pageContent.contains(selectedSection)) {
                selectedSection.hidden = false;
            } else {
                sectionId = "dashboard";
                window.history.replaceState(null, "", "#dashboard");

                [
                    pageContent.querySelector("#dashboard"),
                    pageContent.querySelector(".dashboard-stats-grid"),
                    ...pageContent.querySelectorAll(".dashboard-content-grid")
                ].forEach(section => {
                    if (section) section.hidden = false;
                });
            }
        }

        document.querySelectorAll(".sidebar-nav .nav-item").forEach(link => {
            link.classList.toggle(
                "active",
                link.getAttribute("href") === `#${sectionId}`
            );
        });

        window.scrollTo({ top: 0, behavior: "auto" });
    }

    if (!window.kiranAINavigationInitialized) {
        window.addEventListener("hashchange", showWorkspaceSection);
        window.kiranAINavigationInitialized = true;
    }

    showWorkspaceSection();
}


// ========================================
// KIRANAI ADMIN DASHBOARD - LIVE SUMMARY
// ========================================

async function loadAdminDashboardSummary() {
    const status = document.getElementById("adminDashboardStatus");
    const refreshButton = document.getElementById("refreshAdminDashboardBtn");

    if (!document.getElementById("adminDashboard")) return;
    if (!isAdminUser()) return;

    if (status) status.textContent = "Loading administration statistics...";
    if (refreshButton) refreshButton.disabled = true;

    try {
        const response = await fetch(
            `${API_URL}/api/v1/admin/summary`,
            { credentials: "include" }
        );

        const data = await response.json();

        if (!response.ok || !data.success) {
            throw new Error(data.detail || "Unable to load admin statistics.");
        }

        const users = data.users || {};
        const documents = data.documents || {};
        const assistant = data.assistant || {};

        const setText = (id, value) => {
            const element = document.getElementById(id);
            if (element) element.textContent = String(value);
        };

        setText("adminTotalUsers", Number(users.total) || 0);
        setText("adminActiveUsers", Number(users.active) || 0);
        setText("adminInactiveUsers", Number(users.inactive) || 0);
        setText("adminTotalAdmins", Number(users.admins) || 0);
        setText("adminNewRegistrations", Number(users.registrations_last_7_days) || 0);

        setText("adminTotalDocuments", Number(documents.total) || 0);
        setText("adminProcessedDocuments", Number(documents.processed) || 0);
        setText("adminFailedDocuments", Number(documents.failed) || 0);
        setText("adminProcessingDocuments", Number(documents.processing) || 0);

        setText("adminTotalConversations", Number(assistant.total_conversations) || 0);
        setText("adminTotalMessages", Number(assistant.total_messages) || 0);
        setText("adminStorageUsed", formatDashboardStorage(documents.storage_bytes));

        if (status) {
            status.textContent = "Administration statistics loaded successfully.";
        }

        setText("adminDashboardUpdatedAt",
            `Last updated: ${new Date().toLocaleString()}`);

        console.info("Admin Dashboard statistics loaded successfully.");

    } catch (error) {
        console.error("Admin Dashboard loading error:", error);

        if (status) {
            status.textContent = "Unable to load admin statistics: " + error.message;
        }

    } finally {
        if (refreshButton) refreshButton.disabled = false;
    }
}

document.addEventListener("click", event => {
    if (event.target.closest("#refreshAdminDashboardBtn")) {
        loadAdminDashboardSummary();
    }
});
