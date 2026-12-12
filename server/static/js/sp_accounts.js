// The Microsoft accounts screen (admins only): the accounts SharePoint is read
// through, bringing them over from the sharepointfiles CLI, signing one in
// here, and the Microsoft app they sign in through.
//
// Refresh tokens pass through here, so the import text, the pasted address and
// the client secret are cleared as soon as they are sent, and their fields are
// data-no-track. Names and error text come from elsewhere: textContent only.
//
// app.js does not know this screen. The line at the foot of the file starts it
// just before the sidebar is built (Nav.init), which is when a screen has to
// have un-hidden its section.
const SpAccounts = {
  // The account that is the default now, for Make default's undo.
  defaultName: "",

  async init( me ) {
    if ( me.role !== "admin" ) return;
    Dom.show( Dom.get( "sp-accounts-panel" ) , true );
    Dom.onSubmit( Dom.get( "sp-import-form" ) , this.onImport.bind( this ) );
    Dom.get( "sp-import-file" ).addEventListener( "change" , this.onFile.bind( this ) );
    Dom.onSubmit( Dom.get( "sp-signin-start-form" ) , this.onSignInStart.bind( this ) );
    Dom.onSubmit( Dom.get( "sp-signin-finish-form" ) , this.onSignInFinish.bind( this ) );
    Dom.onSubmit( Dom.get( "sp-secret-form" ) , this.onSecret.bind( this ) );
    window.addEventListener( "nav" , () => {
      if ( Nav.current() === "sp-accounts" ) this.refresh();
    } );
    await Promise.all( [ this.refresh() , this.refreshApp() ] );
  },

  // Only an https address is made a link or opened.
  safeUrl( value ) {
    return typeof value === "string" && value.startsWith( "https://" ) ? value : "";
  },

  path( name , verb ) {
    return "/api/admin/sp/accounts/" + encodeURIComponent( name ) + "/" + verb;
  },

  // ---- The accounts

  statusCell( account ) {
    if ( account.last_error ) {
      return Dom.el( "td" , { children: [
        Dom.badge( I18n.get( "sharepoint.status_failed" ) , "danger" ),
        Dom.el( "div" , { class: "small text-danger text-break" , text: account.last_error } ),
      ] } );
    }
    if ( account.last_ok_at ) {
      return Dom.el( "td" , { children: [
        Dom.badge( I18n.get( "sharepoint.status_ok" ) , "success" ),
        Dom.el( "div" , { class: "small text-body-secondary" , children: [ Dom.when( account.last_ok_at , "" ) ] } ),
      ] } );
    }
    return Dom.el( "td" , { children: [ Dom.badge( I18n.get( "sharepoint.status_unknown" ) , "secondary" ) ] } );
  },

  button( key , tone , onClick ) {
    return Dom.el( "button" , {
      class: "btn btn-sm btn-outline-" + tone,
      text: I18n.get( key ),
      attrs: { type: "button", "data-write": "" },
      on: { click: onClick },
    } );
  },

  // Refreshes the account's sign-in now. A failure is the answer, so it is
  // shown as one, and the table then shows why.
  async onCheck( account ) {
    try {
      const reply = await Api.post( this.path( account.name , "check" ) );
      const text = I18n.get( "sharepoint.checked" ).replace( "{account}" , () => account.name ).replace( "{username}" , () => reply.username );
      Dom.toast( text , "ok" );
    } catch ( error ) {
      Dom.toast( error.message , "error" );
    }
    await this.refresh();
  },

  // Undoable back to the account that was the default, when there was one.
  async onDefault( account ) {
    const previous = this.defaultName;
    const set = async ( name ) => {
      await Api.post( this.path( name , "default" ) );
      await this.refresh();
    };
    try {
      if ( previous !== "" && previous !== account.name ) {
        await Undo.run( {
          label: I18n.get( "sharepoint.undo_default" ),
          do: () => set( account.name ),
          undo: () => set( previous ),
        } );
      } else {
        await set( account.name );
      }
    } catch ( error ) { App.showError( error.message ); }
  },

  // Delete asks nothing and offers Undo: the server keeps the sign-in for ten
  // minutes. It refuses while a remote reads through the account.
  async onDelete( account ) {
    try {
      await Undo.run( {
        label: I18n.get( "sharepoint.undo_deleted_account" ),
        toast: true,
        do: async () => { await Api.post( this.path( account.name , "delete" ) ); await this.refresh(); },
        undo: async () => { await Api.post( this.path( account.name , "restore" ) ); await this.refresh(); },
      } );
    } catch ( error ) { App.showError( error.message ); }
  },

  async refresh() {
    const body = Dom.get( "sp-accounts-table" ).querySelector( "tbody" );
    await Pager.load( "sp-accounts-table" , "accounts" , async ( offset ) => {
      const page = await Api.request( "/api/sp/accounts" + ( offset ? "?offset=" + offset : "" ) );
      if ( !offset ) this.defaultName = "";
      return page;
    } , ( account ) => {
      if ( account.default ) this.defaultName = account.name;
      body.appendChild( Dom.el( "tr" , { children: [
        Dom.el( "td" , { class: "text-break" , text: account.name } ),
        Dom.el( "td" , { class: "text-break" , text: account.username } ),
        Dom.el( "td" , { children: account.default ? [ Dom.badge( I18n.get( "sharepoint.default_badge" ) , "primary" ) ] : [] } ),
        Dom.el( "td" , { text: String( account.remotes ) } ),
        this.statusCell( account ),
        Dom.el( "td" , { children: [ Dom.rowActions( account.name , [
          this.button( "sharepoint.check_button" , "secondary" , () => this.onCheck( account ) ),
          account.default ? null : this.button( "sharepoint.default_button" , "secondary" , () => this.onDefault( account ) ),
          this.button( "sharepoint.delete_button" , "danger" , () => this.onDelete( account ) ),
        ] ) ] } ),
      ] } ) );
    } );
  },

  // ---- Import

  // The chosen config.yaml goes into the box, where it can be looked at first.
  onFile( event ) {
    const file = event.target.files[ 0 ];
    if ( !file ) return;
    const reader = new FileReader();
    reader.addEventListener( "load" , () => { Dom.get( "sp-import-text" ).value = String( reader.result ); } );
    reader.addEventListener( "error" , () => App.showError( I18n.get( "errors.generic" ) ) );
    reader.readAsText( file );
  },

  statusBadge( status ) {
    const tones = { added: "success" , updated: "success" , skipped: "secondary" , failed: "danger" };
    const key = status === "failed" ? "sharepoint.status_failed_import" : "sharepoint.status_" + status;
    return Dom.badge( I18n.get( key ) || status , tones[ status ] || "secondary" );
  },

  async onImport( event ) {
    event.preventDefault();
    const field = Dom.get( "sp-import-text" );
    const text = field.value;
    if ( text.trim() === "" ) return;
    let reply;
    try {
      reply = await Api.post( "/api/admin/sp/import" , { text: text , replace_remotes: Dom.get( "sp-import-replace" ).checked } );
    } catch ( error ) {
      App.showError( error.message );
      return;
    } finally {
      // Refresh tokens: not kept on the page whatever the answer was.
      field.value = "";
      Dom.get( "sp-import-file" ).value = "";
    }
    const rows = ( items , second ) => items.map( ( item ) => Dom.el( "tr" , { children: [
      Dom.el( "td" , { class: "text-break" , text: item.name } ),
      Dom.el( "td" , { class: "text-break" , text: item[ second ] } ),
      Dom.el( "td" , { children: [ this.statusBadge( item.status ) ] } ),
      Dom.el( "td" , { class: "text-break" , text: item.detail } ),
    ] } ) );
    Dom.swap( Dom.get( "sp-import-accounts-table" ).querySelector( "tbody" ) , ...rows( reply.accounts , "username" ) );
    Dom.swap( Dom.get( "sp-import-remotes-table" ).querySelector( "tbody" ) , ...rows( reply.remotes , "account" ) );
    Pager.label( "sp-import-accounts-table" );
    Pager.label( "sp-import-remotes-table" );
    Dom.text( Dom.get( "sp-import-secret" ) , I18n.get( "sharepoint.import_secret_" + reply.client_secret ) );
    Dom.show( Dom.get( "sp-import-result" ) , true );
    Dom.reveal( Dom.get( "sp-import-result" ) );
    await Promise.all( [ this.refresh() , this.refreshApp() ] );
  },

  // ---- Signing an account in here

  async onSignInStart( event ) {
    event.preventDefault();
    const name = Dom.get( "sp-signin-name" ).value.trim();
    let reply;
    try {
      reply = await Api.post( "/api/admin/sp/signin/start" , { account: name } );
    } catch ( error ) {
      App.showError( error.message );
      return;
    }
    const url = this.safeUrl( reply.authorize_url );
    if ( url === "" ) {
      App.showError( I18n.get( "errors.generic" ) );
      return;
    }
    Dom.show( Dom.get( "sp-signin-done" ) , false );
    const minutes = Math.max( 1 , Math.round( reply.expires_in_seconds / 60 ) );
    Dom.text( Dom.get( "sp-signin-started-text" ) , I18n.get( "sharepoint.signin_started" ).replace( "{minutes}" , () => String( minutes ) ) );
    Dom.get( "sp-signin-link" ).setAttribute( "href" , url );
    Dom.show( Dom.get( "sp-signin-started" ) , true );
    // The link stays for a browser that blocks the new tab.
    window.open( url , "_blank" , "noopener" );
  },

  async onSignInFinish( event ) {
    event.preventDefault();
    const field = Dom.get( "sp-signin-address" );
    let reply;
    try {
      reply = await Api.post( "/api/admin/sp/signin/finish" , { address: field.value.trim() } );
    } catch ( error ) {
      App.showError( error.message );
      return;
    } finally {
      // The address carries the sign-in code: gone once it is sent.
      field.value = "";
    }
    const done = Dom.get( "sp-signin-done" );
    Dom.text( done , I18n.get( "sharepoint.signin_done" ).replace( "{username}" , () => reply.username ).replace( "{account}" , () => reply.account ) );
    Dom.show( done , true );
    Dom.show( Dom.get( "sp-signin-started" ) , false );
    Dom.get( "sp-signin-name" ).value = "";
    await this.refresh();
  },

  // ---- The Microsoft app

  async refreshApp() {
    let app;
    try {
      app = await Api.request( "/api/admin/sp/app" );
    } catch ( error ) {
      App.showError( error.message );
      return;
    }
    Dom.text( Dom.get( "sp-app-client-id" ) , app.client_id );
    Dom.text( Dom.get( "sp-app-tenant" ) , app.tenant );
    Dom.text( Dom.get( "sp-app-scopes" ) , app.scopes );
    Dom.text( Dom.get( "sp-app-redirect" ) , app.redirect_uri );
    Dom.swap( Dom.get( "sp-app-secret" ) , app.has_client_secret
      ? Dom.badge( I18n.get( "sharepoint.app_secret_set" ) , "success" )
      : Dom.badge( I18n.get( "sharepoint.app_secret_missing" ) , "warning" ) );
  },

  async onSecret( event ) {
    event.preventDefault();
    const field = Dom.get( "sp-secret" );
    try {
      await Api.post( "/api/admin/sp/client-secret" , { client_secret: field.value } );
    } catch ( error ) {
      App.showError( error.message );
      return;
    } finally {
      field.value = "";
    }
    Dom.toast( I18n.get( "sharepoint.secret_saved" ) , "ok" );
    await this.refreshApp();
  },
};
