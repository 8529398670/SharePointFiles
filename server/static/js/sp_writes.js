// Who may write to SharePoint: your own switch on the Account screen, and the
// admins' switch for everyone at the top of the Remotes screen. Both are only
// there while sharepoint.write_enabled is on (me.sp_write_enabled), and only a
// browser session may flip them: the server refuses an API key.
//
// app.js calls init once /api/me has answered.
const SpWrites = {
  me: null,

  init( me ) {
    this.me = me;
    if ( !me.sp_write_enabled ) return;
    this.initMine();
    this.initGlobal();
  },

  initMine() {
    if ( this.me.auth !== "session" || this.me.role === "viewer" ) return;
    Dom.show( Dom.get( "sp-writes-panel" ) , true );
    const toggle = Dom.get( "sp-writes-mine" );
    toggle.checked = this.me.sp_writes;
    toggle.addEventListener( "change" , () => this.flip( toggle , "/api/account/sp-writes" , ( on , reply ) => {
      this.me.sp_writes = reply.sp_writes;
      Dom.toast( I18n.get( on ? "sp_writes.mine_on" : "sp_writes.mine_off" ) , "ok" );
    } ) );
    this.renderMine();
  },

  // A reminder on the Account card while everyone's switch is off.
  renderMine() {
    const note = Dom.get( "sp-writes-global-note" );
    Dom.text( note , I18n.get( "sp_writes.global_off_note" ) );
    Dom.show( note , !this.me.sp_writes_global );
  },

  initGlobal() {
    Dom.show( Dom.get( "sp-writes-global-card" ) , true );
    const admin = this.me.role === "admin" && this.me.auth === "session";
    Dom.show( Dom.get( "sp-writes-global-switch" ) , admin );
    Dom.show( Dom.get( "sp-writes-global-status" ) , !admin );
    const toggle = Dom.get( "sp-writes-global" );
    toggle.checked = this.me.sp_writes_global;
    if ( admin ) {
      toggle.addEventListener( "change" , () => this.flip( toggle , "/api/admin/sp/writes" , ( on , reply ) => {
        this.me.sp_writes_global = reply.on;
        Dom.toast( I18n.get( on ? "sp_writes.global_on_toast" : "sp_writes.global_off_toast" ) , "ok" );
        this.renderGlobal();
        this.renderMine();
      } ) );
    }
    this.renderGlobal();
  },

  renderGlobal() {
    Dom.text( Dom.get( "sp-writes-global-status" ) ,
      I18n.get( this.me.sp_writes_global ? "sp_writes.global_status_on" : "sp_writes.global_status_off" ) );
  },

  // Sends the switch's new state; puts it back if the server says no.
  async flip( toggle , path , done ) {
    const wanted = toggle.checked;
    toggle.disabled = true;
    try {
      const reply = await Api.post( path , { on: wanted } );
      done( wanted , reply );
    } catch ( error ) {
      toggle.checked = !wanted;
      App.showError( error.message );
    } finally {
      toggle.disabled = false;
    }
  },
};
