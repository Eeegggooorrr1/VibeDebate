<#import "template.ftl" as layout>
<#import "user-profile-commons.ftl" as userProfileCommons>
<@layout.registrationLayout displayMessage=messagesPerField.exists('global'); section>
 <#if section = "header">${msg("registerTitle")}
 <#elseif section = "form">
  <form id="kc-register-form" class="auth-form" action="${url.registrationAction}" method="post">
   <@userProfileCommons.userProfileFormFields; callback, attribute>
    <#if callback == "afterField" && passwordRequired?? && (attribute.name == 'username' || (attribute.name == 'email' && realm.registrationEmailAsUsername))>
     <div class="auth-field"><label class="auth-label" for="password">${msg("password")}</label><input id="password" name="password" type="password" class="auth-input" autocomplete="new-password" required aria-invalid="${messagesPerField.existsError('password')?c}" /><#if messagesPerField.existsError('password')><span class="auth-error" role="alert">${kcSanitize(messagesPerField.get('password'))?no_esc}</span></#if></div>
     <div class="auth-field"><label class="auth-label" for="password-confirm">${msg("passwordConfirm")}</label><input id="password-confirm" name="password-confirm" type="password" class="auth-input" autocomplete="new-password" required aria-invalid="${messagesPerField.existsError('password-confirm')?c}" /><#if messagesPerField.existsError('password-confirm')><span class="auth-error" role="alert">${kcSanitize(messagesPerField.get('password-confirm'))?no_esc}</span></#if></div>
    </#if>
   </@userProfileCommons.userProfileFormFields>
   <#if termsAcceptanceRequired?? && termsAcceptanceRequired>
    <div class="auth-agreement">
     <label for="termsAccepted">
      <input id="termsAccepted" name="termsAccepted" type="checkbox" required aria-invalid="${messagesPerField.existsError('termsAccepted')?c}" <#if messagesPerField.existsError('termsAccepted')>aria-describedby="agreement-error"</#if> />
      <span>${msg("agreementAccept")}</span>
     </label>
     <a class="auth-link" href="${url.resourcesPath}/agreement.html" target="_blank" rel="noopener">${msg("agreementTitle")}</a>
     <#if messagesPerField.existsError('termsAccepted')><span id="agreement-error" class="auth-error" role="alert">${kcSanitize(messagesPerField.get('termsAccepted'))?no_esc}</span></#if>
    </div>
   </#if>
   <#if recaptchaRequired??><div class="g-recaptcha" data-sitekey="${recaptchaSiteKey}" data-action="${recaptchaAction}"></div></#if>
   <button type="submit" class="auth-submit">${msg("doRegister")}</button>
   <a class="auth-link" href="${url.loginUrl}">${msg("doLogIn")}</a>
  </form>
 </#if>
</@layout.registrationLayout>

