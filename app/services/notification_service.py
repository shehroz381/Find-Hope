from app.models import db, Notification, ActivityLog

class NotificationService:
    @staticmethod
    def send_notification(user_id, title, message, notif_type='system', link_url=None):
        """
        Creates and stores a user notification.
        """
        try:
            notif = Notification(
                user_id=user_id,
                title=title,
                message=message,
                type=notif_type,
                link_url=link_url
            )
            db.session.add(notif)
            db.session.commit()
            return notif
        except Exception as e:
            db.session.rollback()
            return None

    @staticmethod
    def notify_police_officers(title, message, notif_type='alert', link_url=None):
        """
        Broadcasts an alert or update to all verified police officers.
        """
        from app.models import User
        try:
            officers = User.query.filter(User.role == 'police', User.is_active == True).all()
            for off in officers:
                notif = Notification(
                    user_id=off.id,
                    title=title,
                    message=message,
                    type=notif_type,
                    link_url=link_url
                )
                db.session.add(notif)
            db.session.commit()
            return True
        except Exception as e:
            db.session.rollback()
            return False

    @staticmethod
    def notify_admins(title, message, notif_type='alert', link_url=None):
        """
        Broadcasts an alert or update to all administrators.
        """
        from app.models import User
        try:
            admins = User.query.filter(User.role == 'admin', User.is_active == True).all()
            for admin in admins:
                notif = Notification(
                    user_id=admin.id,
                    title=title,
                    message=message,
                    type=notif_type,
                    link_url=link_url
                )
                db.session.add(notif)
            db.session.commit()
            return True
        except Exception as e:
            db.session.rollback()
            return False

    @staticmethod
    def broadcast_match_detection(missing_person, location_name, confidence, match_id=None, detection_id=None):
        """
        Dispatches simultaneous real-time notifications to Police, Citizen (Family), and Admin portals.
        """
        from datetime import datetime
        time_str = datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S UTC')
        mp_name = missing_person.full_name
        case_num = missing_person.case_number or f"MP-{missing_person.id}"
        conf_str = f"{round(confidence, 1)}%" if isinstance(confidence, (int, float)) else str(confidence)

        # 1. Notify Police Officers
        NotificationService.notify_police_officers(
            title=f"🚨 CCTV MATCH DETECTED: {mp_name}",
            message=f"Live camera at {location_name} detected a match for {mp_name} (Case #{case_num}) with {conf_str} confidence at {time_str}. Verification needed.",
            notif_type='match_found',
            link_url="/police/ai-alerts"
        )

        # 2. Notify Family / Reporter (User Portal)
        if missing_person.reporter_id:
            NotificationService.send_notification(
                user_id=missing_person.reporter_id,
                title=f"🚨 Potential Sighting Alert: {mp_name}",
                message=f"Live surveillance camera at {location_name} detected a potential match for your report ({mp_name}) with {conf_str} confidence on {time_str}. Police have been notified.",
                notif_type='match_found',
                link_url=f"/user/track-case?case_number={case_num}"
            )

        # 3. Notify System Administrators
        NotificationService.notify_admins(
            title=f"🚨 Live Camera Alert: {mp_name}",
            message=f"Biometric detection triggered on camera at {location_name} for Case #{case_num} ({mp_name}) with {conf_str} confidence on {time_str}.",
            notif_type='match_found',
            link_url="/admin/monitoring"
        )

class LogService:
    @staticmethod
    def log_activity(user_id, action, entity_type=None, entity_id=None, details=None, ip_address=None):
        """
        Records system audit trail entry.
        """
        try:
            log = ActivityLog(
                user_id=user_id,
                action=action,
                entity_type=entity_type,
                entity_id=entity_id,
                details=details,
                ip_address=ip_address
            )
            db.session.add(log)
            db.session.commit()
            return log
        except Exception as e:
            db.session.rollback()
            return None
