import { Route, Routes } from "react-router-dom";
import { Layout } from "./components/Layout";
import { RequireAuth } from "./components/ui";
import { AssistantPage } from "./pages/AssistantPage";
import { CreditsPage } from "./pages/CreditsPage";
import { CataloguePage } from "./pages/CataloguePage";
import { LandingPage } from "./pages/LandingPage";
import { NotificationsPage } from "./pages/NotificationsPage";
import { ProfilePage } from "./pages/ProfilePage";
import { WatchlistPage } from "./pages/WatchlistPage";
import { ProductPage } from "./pages/ProductPage";
import { LoginPage, SignupPage } from "./pages/AuthPages";
import { CartPage } from "./pages/CartPage";
import { CheckoutPage } from "./pages/CheckoutPage";
import { OrdersPage } from "./pages/OrdersPage";
import { WinsPage } from "./pages/WinsPage";
import { MyBidsPage } from "./pages/MyBidsPage";
import { AdminPage } from "./pages/AdminPage";
import { ListingFormPage } from "./pages/ListingFormPage";
import { NotFoundPage } from "./pages/NotFoundPage";

export function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<LandingPage />} />
        <Route path="browse" element={<CataloguePage />} />
        <Route path="assistant" element={<AssistantPage />} />
        <Route path="credits" element={<CreditsPage />} />
        <Route path="p/:id" element={<ProductPage />} />
        <Route path="login" element={<LoginPage />} />
        <Route path="signup" element={<SignupPage />} />
        <Route path="cart" element={<RequireAuth><CartPage /></RequireAuth>} />
        <Route path="checkout" element={<RequireAuth><CheckoutPage /></RequireAuth>} />
        <Route path="orders" element={<RequireAuth><OrdersPage /></RequireAuth>} />
        <Route path="wins" element={<RequireAuth><WinsPage /></RequireAuth>} />
        <Route path="bids" element={<RequireAuth><MyBidsPage /></RequireAuth>} />
        <Route path="watchlist" element={<RequireAuth><WatchlistPage /></RequireAuth>} />
        <Route path="notifications" element={<RequireAuth><NotificationsPage /></RequireAuth>} />
        <Route path="profile" element={<RequireAuth><ProfilePage /></RequireAuth>} />
        <Route path="admin" element={<RequireAuth role="admin"><AdminPage /></RequireAuth>} />
        <Route path="admin/new" element={<RequireAuth role="admin"><ListingFormPage /></RequireAuth>} />
        <Route path="admin/:id/edit" element={<RequireAuth role="admin"><ListingFormPage /></RequireAuth>} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}
