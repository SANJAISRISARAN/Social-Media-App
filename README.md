# 🌐 IntraSocial – Internal Social Networking Platform

**Connect. Communicate. Collaborate.**

IntraSocial is an internal social networking platform designed to connect people within an organization, institution, or local network. It provides a centralized space where users can create posts, share updates, interact with others, and communicate through private messaging.

Built using **Python, FastAPI, Streamlit, and SQLite**, IntraSocial combines modern social networking features with secure authentication and a simple, user-friendly interface.

## 🚀 Key Features

### 👤 User Authentication
- User registration and login.
- Secure password hashing using bcrypt.
- JWT-based authentication.
- Protected routes and user-specific access.
- Role-based access control.

### 📰 Social Feed
- Create and publish posts.
- View posts from other users.
- Like and comment on posts.
- Explore community activity.
- Personalized feed generation.

### 💬 Private Messaging
- Send and receive private messages.
- View conversations between users.
- Maintain conversation history.
- Access messages through an organized chat interface.

### 👥 User Profiles
- View user profiles.
- Manage personal information.
- Explore other registered users.

### 🔍 Explore
- Discover posts and users.
- Explore platform activities.
- Interact with the community.

### ⚙️ Additional Features
- Modular frontend and backend architecture.
- SQLite-based persistent storage.
- Image and file upload support.
- Asynchronous operations using Python AsyncIO.
- Decorator-based authentication and authorization.
- Responsive and modern glassmorphism-inspired UI.

## 🛠️ Tech Stack

| Technology | Purpose |
|---|---|
| Python | Core programming language |
| FastAPI | Backend REST API |
| Streamlit | Frontend interface |
| SQLite | Database |
| Pydantic | Data validation |
| JWT | Authentication |
| Bcrypt | Password hashing |
| AsyncIO | Asynchronous programming |
| HTTPX | HTTP communication |
| Aiohttp | Asynchronous HTTP requests |
| Pytest | Testing |

## 🏗️ Project Architecture

```text
IntraSocial/
│
├── backend/
│   ├── main.py
│   ├── models/
│   ├── schemas/
│   ├── routers/
│   │   ├── users.py
│   │   ├── posts.py
│   │   ├── comments.py
│   │   └── messages.py
│   ├── services/
│   └── database/
│
├── frontend/
│   ├── app.py
│   ├── api_client.py
│   ├── components/
│   ├── pages/
│   │   ├── home.py
│   │   ├── explore.py
│   │   ├── messages.py
│   │   ├── profile.py
│   │   ├── create_post.py
│   │   └── settings.py
│   └── styles/
│
├── uploads/
├── tests/
├── requirements.txt
├── .env.example
├── .gitignore
└── README.md
```

*Note: This is the intended high-level project structure; actual filenames may vary.*

## ⚙️ Installation and Setup

### 1. Clone the Repository

```bash
git clone https://github.com/YOUR_USERNAME/intrasocial.git
cd intrasocial
```

### 2. Create a Virtual Environment

```bash
python -m venv venv
```

### 3. Activate the Environment

**Windows PowerShell:**

```powershell
.\venv\Scripts\Activate.ps1
```

### 4. Install Dependencies

```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 5. Configure Environment Variables

Create a `.env` file using `.env.example` as a reference.

Configure the required settings, such as:

```env
SECRET_KEY=your_secure_secret_key
DATABASE_URL=your_database_configuration
```

Use the actual variable names expected by your application. Never upload your real `.env` file to GitHub.

## ▶️ Running the Application

IntraSocial requires two separate terminal sessions.

### Terminal 1 – Start FastAPI Backend

Run from the project root:

```bash
python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
```

Backend API:

```text
http://localhost:8000
```

API Documentation:

```text
http://localhost:8000/docs
```

### Terminal 2 – Start Streamlit Frontend

```bash
python -m streamlit run frontend/app.py --server.address 0.0.0.0 --server.port 8501
```

Frontend URL:

```text
http://localhost:8501
```

## 🌍 LAN Deployment

IntraSocial can be accessed by multiple devices connected to the same local network, provided network and firewall settings allow communication.

### Steps

1. Start the backend and frontend on the host laptop.
2. Connect other laptops to the same Wi-Fi network or mobile hotspot.
3. Find the host laptop's local IPv4 address using:

```powershell
ipconfig
```

4. Open the frontend using the host IP on other devices:

```text
http://HOST_IP:8501
```

Replace `HOST_IP` with the actual IPv4 address of the host laptop.

**Important:** Keep the database and uploaded files on the host machine. Do not expose the development server directly to the public internet.

## 🧪 Testing

Run the test suite from the project root:

```bash
python -m pytest
```

The final development test run reported **8 passed tests**. Run the tests again after making changes to verify the current version.

## 🔐 Security Features

- Password hashing with bcrypt.
- JWT-based authentication.
- Protected API endpoints.
- Role-based permissions.
- User-specific data access.
- Environment-based secret management.

## 🔮 Future Enhancements

- Real-time messaging using WebSockets.
- Online/offline user status.
- Push notifications.
- Group conversations.
- Advanced search and discovery.
- PostgreSQL support for production.
- Docker-based deployment.
- Cloud hosting and custom domain integration.
- Enhanced moderation and administration tools.

## 🎯 Learning Outcomes

This project demonstrates practical implementation of:

- Object-Oriented Programming.
- REST API development.
- Backend and frontend integration.
- Database management.
- Authentication and authorization.
- Python decorators.
- Generators and asynchronous programming.
- API testing and debugging.
- LAN-based application deployment.

## 👨‍💻 Developer

**Sanjai Sri Saran**

GitHub: [@SANJAISRISARAN](https://github.com/SANJAISRISARAN)

## 📜 License

This project is developed for educational and demonstration purposes. Add an appropriate open-source license before allowing external redistribution.

---

**IntraSocial – Bringing Communities Together, One Connection at a Time.** 🌐
