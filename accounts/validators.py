"""Django's password rules with short, friendly messages."""

from django.contrib.auth import password_validation as rules


class MinimumLengthValidator(rules.MinimumLengthValidator):
    def get_error_message(self):
        return f"Use at least {self.min_length} characters."

    def get_help_text(self):
        return f"At least {self.min_length} characters."


class UserAttributeSimilarityValidator(rules.UserAttributeSimilarityValidator):
    def get_error_message(self):
        return "Too similar to your email."

    def get_help_text(self):
        return "Not like your email."


class CommonPasswordValidator(rules.CommonPasswordValidator):
    def get_error_message(self):
        return "Too easy to guess."

    def get_help_text(self):
        return "Not a common password."


class NumericPasswordValidator(rules.NumericPasswordValidator):
    def get_error_message(self):
        return "Don't use only numbers."

    def get_help_text(self):
        return "Not only numbers."
